"""Public API của observation (A04): check-in, báo triệu chứng, ghi nhận thuốc."""
from __future__ import annotations

import hashlib
import json
from contextlib import contextmanager
from datetime import date, datetime, timezone
from typing import Any
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import Conflict, DomainError, Forbidden, NotFound
from src.core.events import record_event
from src.core.security import AuthContext
from src.modules.care import schedule
from src.modules.care import service as care_service
from src.modules.identity import policy
from src.modules.observation import repository as repo
from src.modules.observation import free_text
from src.modules.observation.schemas import CheckinIn, DuLieu, MedicationTickIn, SymptomIn, normalize_chat
from src.modules.screening import service as screening_service


class Invalid(DomainError):
    status_code = 422
    code = "invalid"


@contextmanager
def _scope(session: Session | None):
    if session is not None:
        yield session
    else:
        with UnitOfWork() as uow:
            yield uow.session


def _hash(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()


def _validate(du_lieu: dict) -> dict:
    try:
        return DuLieu(**du_lieu).to_json()
    except (ValidationError, TypeError) as exc:
        raise Invalid(f"du_lieu khong hop le: {exc}") from exc


def _obs_dict(obs, screening: dict | None = None, created: bool = True) -> dict:
    return {"ma_observation": obs.ma, "ma_dot": obs.ma_dot, "loai": obs.loai, "nguon": obs.nguon,
            "du_lieu": obs.du_lieu, "loi_ke_goc": obs.loi_ke_goc, "ngay_lich": obs.ngay_lich, "tao_luc": obs.tao_luc, "created": created, "screening": screening}


def _log_dict(log) -> dict:
    return {"id": log.ma, "ma_dot": log.ma_dot, "med_key": log.med_key, "cach_dung": log.cach_dung,
            "ngay_du_kien": log.ngay_du_kien, "gio_du_kien": log.gio_du_kien,
            "dung_thuc_te_luc": log.dung_thuc_te_luc, "ma_observation": log.ma_observation}


def _own_episode(ctx: AuthContext, s: Session, ma_dot: UUID) -> dict:
    ep = care_service.get_episode_info(s, ma_dot)
    policy.ensure_patient_owns(ctx, ma_benh_nhan=ep["ma_benh_nhan"])
    if ep["trang_thai"] == "da_ket_thuc":
        raise Conflict("Đợt đã kết thúc.")
    return ep


def _store(s: Session, ctx: AuthContext, ma_dot: UUID, *, loai: str, nguon: str, du_lieu: dict, khoa: str,
           ngay_lich: date | None = None, loi_ke_goc: str | None = None, ma_tin_nhan_goc: UUID | None = None,
           quan_sat_luc: datetime | None = None, ma_ke_hoach: UUID | None = None, ma_ban_truoc: UUID | None = None):
    """Chống trùng: cùng (nguoi_gui, khoa) + cùng hash -> bản cũ (created False); khác hash -> Conflict."""
    digest = _hash(loai, nguon, du_lieu, ngay_lich, loi_ke_goc)
    old = repo.find_by_key(s, ctx.user_id, khoa)
    if old is not None:
        if old.ma_bam_noi_dung != digest:
            raise Conflict("Khóa chống trùng đã dùng với nội dung khác.")
        return old, False
    obs = repo.add_observation(
        s, ma_dot=ma_dot, ma_ke_hoach=ma_ke_hoach, nguoi_gui=ctx.user_id, loai=loai, nguon=nguon, du_lieu=du_lieu,
        loi_ke_goc=loi_ke_goc, ma_tin_nhan_goc=ma_tin_nhan_goc, ngay_lich=ngay_lich, quan_sat_luc=quan_sat_luc,
        khoa_chong_trung=khoa, ma_bam_noi_dung=digest, ma_ban_truoc=ma_ban_truoc)
    return obs, True


def _screen(s: Session, obs) -> dict:
    return screening_service.screen_observation(
        s, ma_observation=obs.ma, ma_dot=obs.ma_dot, ma_ke_hoach=obs.ma_ke_hoach, du_lieu=obs.du_lieu)


def submit_checkin(ctx: AuthContext, ma_dot: UUID, body: CheckinIn, session: Session | None = None) -> dict:
    """Check-in dạng form, cần kế hoạch đang hiệu lực; tick thuốc kèm theo cùng giao dịch; rồi sàng lọc."""
    note = (body.loi_ke_goc or "").strip()
    with _scope(session) as s:
        _own_episode(ctx, s, ma_dot)
        plan = care_service.get_active_plan_internal(s, ma_dot)
        if plan is None:
            raise Conflict("Đợt chưa có kế hoạch đã duyệt.")
        du_lieu, from_note = _validate(body.du_lieu), {}
        old = repo.find_by_key(s, ctx.user_id, body.khoa_chong_trung)
        if note and old is not None:   # gửi lại: dùng lại phần đã đọc từ lời kể (LLM có thể trả khác); _store so hash
            from_note = {k: v["gia_tri"] for k, v in (old.du_lieu or {}).items()
                         if isinstance(v, dict) and v.get("nguon") == "ai_trich_xuat"}
            du_lieu = {**du_lieu, **{k: old.du_lieu[k] for k in from_note}}
        elif note:                     # ô "Triệu chứng khác": đọc như chat rồi gộp, sàng lọc trên dữ liệu đã gộp
            du_lieu, from_note = free_text.merge(du_lieu, free_text.read(note, ctx))
            du_lieu = _validate(du_lieu)
        obs, created = _store(s, ctx, ma_dot, loai="checkin", nguon="form", du_lieu=du_lieu, khoa=body.khoa_chong_trung,
                              ngay_lich=body.ngay_lich, loi_ke_goc=body.loi_ke_goc, ma_ke_hoach=plan["id"])
        for tick in body.thuoc:
            _tick(s, ctx, ma_dot, plan, tick, ma_observation=obs.ma)
        return {**_obs_dict(obs, _screen(s, obs), created), "tu_loi_ke": from_note}


def submit_symptom(ctx: AuthContext, ma_dot: UUID, body: SymptomIn, session: Session | None = None) -> dict:
    """Báo triệu chứng qua form. Không cần kế hoạch duyệt (ma_ke_hoach có thể NULL)."""
    with _scope(session) as s:
        _own_episode(ctx, s, ma_dot)
        plan = care_service.get_active_plan_internal(s, ma_dot)
        obs, created = _store(s, ctx, ma_dot, loai="symptom", nguon="form", du_lieu=_validate(body.du_lieu),
                              khoa=body.khoa_chong_trung, loi_ke_goc=body.loi_ke_goc, quan_sat_luc=body.quan_sat_luc,
                              ma_ke_hoach=plan["id"] if plan else None)
        return _obs_dict(obs, _screen(s, obs), created)


def submit_from_chat(ctx: AuthContext, du_lieu: dict, raw_text: str, session: Session | None = None,
                     ma_tin_nhan_goc: UUID | None = None) -> dict:
    """Lưu observation (loai symptom, nguon chat, các trường ai_trich_xuat) rồi sàng lọc tất định.

    `ma_dot` lấy từ ctx. `ma_tin_nhan_goc` nên truyền khi đã có tin nhắn (DATABASE_DESIGN yêu cầu cho chat).
    """
    if ctx.ma_dot is None:
        raise NotFound("Không có đợt theo dõi đang mở.")
    with _scope(session) as s:
        _own_episode(ctx, s, ctx.ma_dot)
        clean = _validate(normalize_chat(du_lieu))
        plan = care_service.get_active_plan_internal(s, ctx.ma_dot)
        digest = _hash(clean, raw_text)[:32]
        khoa = f"chat:{ma_tin_nhan_goc}" if ma_tin_nhan_goc else f"chat:{digest}"
        obs, created = _store(s, ctx, ctx.ma_dot, loai="symptom", nguon="chat", du_lieu=clean, khoa=khoa,
                              loi_ke_goc=raw_text, ma_tin_nhan_goc=ma_tin_nhan_goc,
                              quan_sat_luc=datetime.now(timezone.utc), ma_ke_hoach=plan["id"] if plan else None)
        return _obs_dict(obs, _screen(s, obs), created)


def _tick(s: Session, ctx: AuthContext, ma_dot: UUID, plan: dict, tick: MedicationTickIn,
          ma_observation: UUID | None = None) -> dict:
    med = next((m for m in plan["noi_dung"].get("thuoc", []) if m["med_key"] == tick.med_key), None)
    if med is None:
        raise Invalid(f"med_key khong co trong ke hoach: {tick.med_key}")
    when = tick.dung_thuc_te_luc or datetime.now(timezone.utc)
    if med["cach_dung"] == "theo_lich":
        if tick.ngay_du_kien is None or tick.gio_du_kien not in med.get("gio", []):
            raise Invalid("Thuoc theo_lich can ngay_du_kien va gio_du_kien thuoc lich cua ke hoach.")
        if (tick.med_key, tick.gio_du_kien) not in schedule.medication_slots(plan["noi_dung"], tick.ngay_du_kien):
            raise Invalid("Ngay du kien nam ngoai thoi gian dung thuoc (tu_ngay/den_ngay) trong ke hoach.")
        khoa = f"med:{ma_dot}:{tick.med_key}:{tick.ngay_du_kien}:{tick.gio_du_kien}"
        existing = repo.find_scheduled_log(s, ma_dot, tick.med_key, tick.ngay_du_kien, tick.gio_du_kien)
        if existing is not None:               # một lần dùng chỉ một ghi nhận
            return _log_dict(existing)
    else:
        if tick.ngay_du_kien or tick.gio_du_kien:
            raise Invalid("Thuoc khi_can khong co ngay/gio du kien.")
        khoa = f"med:{ma_dot}:{tick.med_key}:{when.isoformat()}"
        existing = repo.find_log_by_key(s, ctx.user_id, khoa)
        if existing is not None:
            return _log_dict(existing)
    log = repo.add_log(s, ma_dot=ma_dot, ma_ke_hoach=plan["id"], nguoi_gui=ctx.user_id, med_key=tick.med_key,
                       cach_dung=med["cach_dung"], ngay_du_kien=tick.ngay_du_kien, gio_du_kien=tick.gio_du_kien,
                       dung_thuc_te_luc=when, ma_observation=ma_observation, khoa_chong_trung=khoa,
                       ma_bam_noi_dung=_hash(tick.med_key, tick.ngay_du_kien, tick.gio_du_kien, when))
    return _log_dict(log)


def tick_medication(ctx: AuthContext, ma_dot: UUID, tick: MedicationTickIn, session: Session | None = None) -> dict:
    with _scope(session) as s:
        _own_episode(ctx, s, ma_dot)
        plan = care_service.get_active_plan_internal(s, ma_dot)
        if plan is None:
            raise Conflict("Đợt chưa có kế hoạch đã duyệt.")
        return _tick(s, ctx, ma_dot, plan, tick)


def list_medication_logs(ctx: AuthContext, ma_dot: UUID, ngay: date | None = None, session: Session | None = None,
                         tu_ngay: date | None = None, den_ngay: date | None = None) -> list[dict]:
    with _scope(session) as s:
        ep = care_service.get_episode_info(s, ma_dot)
        policy.ensure_can_read_episode(ctx, ma_benh_nhan=ep["ma_benh_nhan"], ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        return [_log_dict(x) for x in repo.list_logs(s, ma_dot, ngay, tu_ngay, den_ngay)]


def list_observations(ctx: AuthContext, ma_dot: UUID, limit: int = 50, session: Session | None = None) -> list[dict]:
    with _scope(session) as s:
        ep = care_service.get_episode_info(s, ma_dot)
        policy.ensure_can_read_episode(ctx, ma_benh_nhan=ep["ma_benh_nhan"], ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        return [_obs_dict(o, None, False) for o in repo.list_observations(s, ma_dot, limit)]


def has_checkin_on(session: Session, ma_dot: UUID, ngay: date) -> bool:
    """Nội bộ cho W02."""
    return repo.has_checkin_on(session, ma_dot, ngay)


def last_response_at(session: Session, ma_dot: UUID) -> datetime | None:
    """Nội bộ cho W02: lần phản hồi gần nhất."""
    obs = repo.last_observation(session, ma_dot)
    return obs.tao_luc if obs else None


def correct_medication_log(ctx: AuthContext, ma_log: UUID, dung_thuc_te_luc: datetime,
                           session: Session | None = None) -> dict:
    """Bệnh nhân của đợt sửa giờ dùng thuốc đã ghi: cập nhật bản ghi + care_events(SUA_GHI_NHAN_THUOC) (giờ cũ/mới)."""
    now = datetime.now(timezone.utc)
    if dung_thuc_te_luc.tzinfo is None:
        dung_thuc_te_luc = dung_thuc_te_luc.replace(tzinfo=timezone.utc)
    if dung_thuc_te_luc > now:
        raise Invalid("Giờ dùng thuốc không được ở tương lai.")
    with _scope(session) as s:
        log = repo.get_log(s, ma_log)
        if log is None:
            raise NotFound("Không tìm thấy ghi nhận thuốc.")
        _own_episode(ctx, s, log.ma_dot)
        cu = log.dung_thuc_te_luc
        log.dung_thuc_te_luc = dung_thuc_te_luc
        record_event(s, "SUA_GHI_NHAN_THUOC", ma_dot=log.ma_dot, nguoi_thuc_hien=ctx.user_id,
                     chi_tiet={"ma_log": str(log.ma), "med_key": log.med_key,
                               "dung_thuc_te_luc_cu": cu.isoformat() if cu else None,
                               "dung_thuc_te_luc_moi": dung_thuc_te_luc.isoformat()})
        s.flush()
        return _log_dict(log)


def submit_followup(ctx: AuthContext, ma_ban_truoc: UUID, du_lieu: dict, session: Session | None = None) -> dict:
    """Bổ sung làm rõ triệu chứng: tạo quan sát MỚI trỏ `ma_ban_truoc` rồi sàng lọc lại; không ghi đè bản cũ.
    Mỗi bản chỉ bổ sung một lần: gửi lại cùng nội dung trả bản đã tạo, khác nội dung -> Conflict."""
    with _scope(session) as s:
        prev = repo.get_observation(s, ma_ban_truoc)
        if prev is None:
            raise NotFound("Không tìm thấy phiếu cần bổ sung.")
        _own_episode(ctx, s, prev.ma_dot)
        if prev.loai != "symptom":
            raise Invalid("Chỉ bổ sung được phiếu triệu chứng.")
        du_lieu = _validate(du_lieu)
        plan = care_service.get_active_plan_internal(s, prev.ma_dot)
        obs, created = _store(s, ctx, prev.ma_dot, loai="symptom", nguon="form", du_lieu=du_lieu,
                              khoa=f"followup:{ma_ban_truoc}", quan_sat_luc=datetime.now(timezone.utc),
                              ma_ke_hoach=plan["id"] if plan else None, ma_ban_truoc=ma_ban_truoc)
        return _obs_dict(obs, _screen(s, obs), created)
