"""Public API của cases (A07): hồ sơ xử lý cảnh báo / liên hệ / hỗ trợ."""
from __future__ import annotations

import hashlib
from contextlib import contextmanager
from datetime import date, datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import Conflict, DomainError, Forbidden, NotFound
from src.core.events import record_event
from src.core.security import AuthContext
from src.modules.care import service as care_service
from src.modules.cases import repository as repo
from src.modules.identity import policy

LOAI_VIEC = ("canh_bao", "yeu_cau_lien_he", "ho_tro_cham_soc")
UU_TIEN = ("KHAN", "CAO", "THUONG")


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


def _dict(c) -> dict:
    return {"id": c.ma, "ma_dot": c.ma_dot, "loai_viec": c.loai_viec, "uu_tien": c.uu_tien, "trang_thai": c.trang_thai,
            "nguoi_xu_ly_id": c.nguoi_xu_ly_id, "huong_dan_tiep_theo": c.huong_dan_tiep_theo,
            "quyet_dinh_bac_si": c.quyet_dinh_bac_si, "ket_qua_dong": c.ket_qua_dong,
            "tao_luc": getattr(c, "tao_luc", None),
            "ma_sang_loc": c.ma_sang_loc, "ma_tin_nhan": c.ma_tin_nhan}


_CHAT_INTENT = {"khan_cap": "Bệnh nhân báo dấu hiệu khẩn cấp qua trợ lý",
                "bao_trieu_chung": "Bệnh nhân báo triệu chứng qua trợ lý"}


def _with_reasons(s: Session, cases: list) -> list[dict]:
    """Gắn `ly_do_lam_sang` (danh sách câu ngắn) để điều dưỡng biết vì sao hồ sơ được mở."""
    screens = repo.screening_reasons(s, [c.ma_sang_loc for c in cases if c.ma_sang_loc])
    chats = repo.chat_sources(s, [c.ma_tin_nhan for c in cases if c.ma_tin_nhan])
    out = []
    for c in cases:
        d = _dict(c)
        reasons: list[str] = []
        if c.ma_sang_loc and c.ma_sang_loc in screens:
            quy_tac = (screens[c.ma_sang_loc]["ly_do"] or {}).get("quy_tac") or []
            reasons = [q["ly_do"] for q in quy_tac if q.get("ly_do")]
        elif c.ma_tin_nhan and c.ma_tin_nhan in chats:
            m = chats[c.ma_tin_nhan]
            text_ = (m["noi_dung"] or "").strip()
            if len(text_) > 160:
                text_ = text_[:157] + "…"
            reasons = [_CHAT_INTENT.get(m["intent"], "Bệnh nhân nhắn qua trợ lý") + (f": “{text_}”" if text_ else "")]
        d["ly_do_lam_sang"] = reasons
        out.append(d)
    return out


def _get(s: Session, ma: UUID):
    c = repo.get(s, ma)
    if c is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    return c


def _create(s: Session, *, ma_dot, loai, uu_tien, khoa, actor: UUID | None, ly_do: str | None = None,
            huong_dan: str | None = None, ma_sang_loc: UUID | None = None, ma_tin_nhan: UUID | None = None):
    """Idempotent theo `khoa_chuyen_ho_tro` (retry không tạo trùng)."""
    if loai not in LOAI_VIEC or uu_tien not in UU_TIEN:
        raise Invalid("loai hoac uu_tien khong hop le.")
    old = repo.get_by_key(s, khoa)
    if old is not None:
        return old, False
    c = repo.add(s, ma_dot=ma_dot, loai_viec=loai, uu_tien=uu_tien, trang_thai="CHO_NHAN", khoa_chuyen_ho_tro=khoa,
                 huong_dan_tiep_theo=huong_dan, ma_sang_loc=ma_sang_loc, ma_tin_nhan=ma_tin_nhan)
    record_event(s, "MO_HO_SO", ma_dot=ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=actor, ly_do=ly_do,
                 chi_tiet={"loai_viec": loai, "uu_tien": uu_tien, "khoa": khoa})
    return c, True


def open_case(ctx: AuthContext, loai: str, uu_tien: str, ly_do: str, session: Session | None = None,
              ma_tin_nhan: UUID | None = None) -> dict:
    """Bệnh nhân (qua chat/form) mở hồ sơ cho đợt đang mở của mình; ly_do ghi vào care_events."""
    if ctx.ma_dot is None:
        raise NotFound("Không có đợt theo dõi đang mở.")
    with _scope(session) as s:
        ep = care_service.get_episode_info(s, ctx.ma_dot)
        policy.ensure_patient_owns(ctx, ma_benh_nhan=ep["ma_benh_nhan"])
        if ma_tin_nhan:
            khoa = f"chat:{ma_tin_nhan}"
        else:
            khoa = f"ctx:{ctx.ma_dot}:{loai}:{date.today()}:{hashlib.sha256(ly_do.encode()).hexdigest()[:12]}"
        c, created = _create(s, ma_dot=ctx.ma_dot, loai=loai, uu_tien=uu_tien, khoa=khoa, actor=ctx.user_id,
                             ly_do=ly_do, ma_tin_nhan=ma_tin_nhan)
        return {**_dict(c), "created": created}


def open_from_screening(session: Session, *, ma_dot: UUID, ma_sang_loc: UUID, loai_viec: str, uu_tien: str,
                        huong_dan: str | None) -> dict:
    """Hệ thống mở hồ sơ từ sàng lọc DO/VANG, khóa `screen:{ma_sang_loc}`."""
    c, created = _create(session, ma_dot=ma_dot, loai=loai_viec, uu_tien=uu_tien, khoa=f"screen:{ma_sang_loc}",
                         actor=None, ly_do="Sàng lọc", huong_dan=huong_dan, ma_sang_loc=ma_sang_loc)
    return {**_dict(c), "created": created}


def open_from_non_response(session: Session, *, ma_dot: UUID, ngay: date, ly_do: str) -> dict:
    """W02: yêu cầu liên hệ khi mất phản hồi, khóa `nr:{ma_dot}:{ngay}`. Không gán nguy cơ lâm sàng."""
    c, created = _create(session, ma_dot=ma_dot, loai="yeu_cau_lien_he", uu_tien="THUONG",
                         khoa=f"nr:{ma_dot}:{ngay}", actor=None, ly_do=ly_do)
    return {**_dict(c), "created": created}


OPEN_STATES = ("CHO_NHAN", "DANG_XU_LY", "CHO_BAC_SI")


def get_case_internal(session: Session, ma_ho_so: UUID) -> dict | None:
    """Nội bộ (trao đổi tin nhắn): hồ sơ + bệnh nhân/bác sĩ của đợt; None nếu không có."""
    c = repo.get(session, ma_ho_so)
    if c is None:
        return None
    ep = care_service.get_episode_info(session, c.ma_dot)
    return {**_dict(c), "dang_mo": c.trang_thai in OPEN_STATES, "ma_benh_nhan": ep["ma_benh_nhan"],
            "ma_bac_si_phu_trach": ep["ma_bac_si_phu_trach"]}


def list_open_cases(ctx: AuthContext, session: Session | None = None) -> list[dict]:
    """Danh sách chung cho điều dưỡng; bác sĩ chỉ thấy hồ sơ CHO_BAC_SI của đợt mình phụ trách."""
    policy.ensure_role(ctx, "dieu_duong", "bac_si")
    with _scope(session) as s:
        if ctx.role == "dieu_duong":
            return _with_reasons(s, repo.list_open(s))
        mine = [c for c in repo.list_open(s, ("CHO_BAC_SI",))
                if care_service.get_episode_info(s, c.ma_dot)["ma_bac_si_phu_trach"] == ctx.user_id]
        return _with_reasons(s, mine)


def claim_case(ctx: AuthContext, ma_ho_so: UUID, session: Session | None = None) -> dict:
    policy.ensure_role(ctx, "dieu_duong")
    with _scope(session) as s:
        c = _get(s, ma_ho_so)
        if not repo.claim(s, ma_ho_so, ctx.user_id, datetime.now(timezone.utc)):
            raise Conflict("Hồ sơ đã có người nhận hoặc không ở trạng thái CHO_NHAN.")
        s.refresh(c)
        record_event(s, "NHAN_VIEC", ma_dot=c.ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=ctx.user_id)
        return _dict(c)


def _assigned_nurse(ctx: AuthContext, c) -> None:
    if ctx.role != "dieu_duong" or c.nguoi_xu_ly_id != ctx.user_id:
        raise Forbidden("Chỉ điều dưỡng đang xử lý hồ sơ được thực hiện.")


def release_case(ctx: AuthContext, ma_ho_so: UUID, ly_do: str, session: Session | None = None) -> dict:
    """Trả việc: DANG_XU_LY -> CHO_NHAN."""
    with _scope(session) as s:
        c = _get(s, ma_ho_so)
        _assigned_nurse(ctx, c)
        if c.trang_thai != "DANG_XU_LY":
            raise Conflict("Chỉ trả được hồ sơ đang xử lý.")
        c.trang_thai, c.nguoi_xu_ly_id, c.nhan_luc = "CHO_NHAN", None, None
        record_event(s, "TRA_VIEC", ma_dot=c.ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=ctx.user_id, ly_do=ly_do)
        s.flush()
        return _dict(c)


def escalate_to_doctor(ctx: AuthContext, ma_ho_so: UUID, huong_dan_tiep_theo: str | None = None,
                       session: Session | None = None) -> dict:
    """DANG_XU_LY -> CHO_BAC_SI; điều dưỡng vẫn giữ hồ sơ (BR-17)."""
    with _scope(session) as s:
        c = _get(s, ma_ho_so)
        _assigned_nurse(ctx, c)
        if c.trang_thai != "DANG_XU_LY":
            raise Conflict("Chỉ chuyển được hồ sơ đang xử lý.")
        c.trang_thai = "CHO_BAC_SI"
        if huong_dan_tiep_theo:
            c.huong_dan_tiep_theo = huong_dan_tiep_theo
        record_event(s, "CHUYEN_BAC_SI", ma_dot=c.ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=ctx.user_id)
        s.flush()
        return _dict(c)


def doctor_decide(ctx: AuthContext, ma_ho_so: UUID, quyet_dinh: str, ma_ke_hoach_moi: UUID | None = None,
                  session: Session | None = None) -> dict:
    """Bác sĩ phụ trách đợt ghi quyết định; hồ sơ về DANG_XU_LY cho điều dưỡng thực hiện. Đính chính ghi đè (bản cũ trong care_events)."""
    with _scope(session) as s:
        c = _get(s, ma_ho_so)
        ep = care_service.get_episode_info(s, c.ma_dot)
        policy.ensure_attending_doctor(ctx, ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        if c.trang_thai != "CHO_BAC_SI":
            raise Conflict("Hồ sơ không ở trạng thái CHO_BAC_SI.")
        old = c.quyet_dinh_bac_si
        c.quyet_dinh_bac_si, c.bac_si_quyet_dinh_luc = quyet_dinh, datetime.now(timezone.utc)
        if ma_ke_hoach_moi:
            c.ma_ke_hoach_moi = ma_ke_hoach_moi   # TODO: kiểm tra cùng đợt qua care.service
        c.trang_thai = "DANG_XU_LY"
        record_event(s, "BAC_SI_QUYET_DINH", ma_dot=c.ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=ctx.user_id,
                     chi_tiet={"quyet_dinh_cu": old})
        s.flush()
        return _dict(c)


def close_case(ctx: AuthContext, ma_ho_so: UUID, ket_qua_dong: str, session: Session | None = None) -> dict:
    if not ket_qua_dong.strip():
        raise Invalid("Đóng hồ sơ cần ket_qua_dong.")
    with _scope(session) as s:
        c = _get(s, ma_ho_so)
        _assigned_nurse(ctx, c)
        if c.trang_thai != "DANG_XU_LY":
            raise Conflict("Chỉ đóng được hồ sơ đang xử lý.")
        c.trang_thai, c.ket_qua_dong, c.dong_luc = "HOAN_TAT", ket_qua_dong, datetime.now(timezone.utc)
        record_event(s, "DONG_HO_SO", ma_dot=c.ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=ctx.user_id, ly_do=ket_qua_dong)
        s.flush()
        return _dict(c)


def cancel_case(ctx: AuthContext, ma_ho_so: UUID, ly_do: str, session: Session | None = None) -> dict:
    """Hủy hồ sơ mở nhầm (-> DA_HUY, cần lý do). Điều dưỡng: hồ sơ CHO_NHAN hoặc hồ sơ mình đang xử lý."""
    policy.ensure_role(ctx, "dieu_duong")
    if not ly_do.strip():
        raise Invalid("Hủy hồ sơ cần lý do.")
    with _scope(session) as s:
        c = _get(s, ma_ho_so)
        if c.trang_thai in ("HOAN_TAT", "DA_HUY"):
            raise Conflict("Hồ sơ đã đóng hoặc đã hủy.")
        if c.trang_thai != "CHO_NHAN":
            _assigned_nurse(ctx, c)
        before = c.trang_thai
        c.trang_thai, c.dong_luc = "DA_HUY", datetime.now(timezone.utc)
        record_event(s, "HUY_HO_SO", ma_dot=c.ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=ctx.user_id, ly_do=ly_do,
                     chi_tiet={"trang_thai_truoc": before})
        s.flush()
        return _dict(c)


def close_open_for_episode(session: Session, ma_dot: UUID, ly_do: str, actor: UUID | None = None) -> int:
    """Nội bộ (kết thúc đợt): đóng mọi hồ sơ còn mở của đợt (HOAN_TAT, có ket_qua_dong). Trả số hồ sơ đã đóng."""
    ket_qua = f"Đóng do kết thúc đợt: {ly_do}"
    n = 0
    for c in repo.list_open_for_episode(session, ma_dot):
        c.trang_thai, c.ket_qua_dong, c.dong_luc = "HOAN_TAT", ket_qua, datetime.now(timezone.utc)
        record_event(session, "DONG_HO_SO", ma_dot=ma_dot, ma_ho_so=c.ma, nguoi_thuc_hien=actor, ly_do=ket_qua)
        n += 1
    session.flush()
    return n
