"""Public API của care (A03): đợt theo dõi và kế hoạch chăm sóc."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import Conflict, DomainError, Forbidden, NotFound
from src.core.events import record_event
from src.core.security import AuthContext
from src.modules.care import repository as repo
from src.modules.care.models import CarePlan
from src.modules.care.schemas import CarePlanContent, DischargeIn, EpisodeCreate, FollowUpIn, PlanOut
from src.modules.identity import policy
from src.modules.notifications import service as notifications_service


TZ = ZoneInfo("Asia/Ho_Chi_Minh")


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


def _plan_dict(p: CarePlan) -> dict:
    return {"id": p.ma, "ma_dot": p.ma_dot, "phien_ban": p.phien_ban, "trang_thai": p.trang_thai,
            "noi_dung": p.noi_dung, "duyet_luc": p.duyet_luc}


def _info(ep) -> dict:
    return {"ma": ep.ma, "ma_benh_nhan": ep.ma_benh_nhan, "ma_bac_si_phu_trach": ep.ma_bac_si_phu_trach,
            "trang_thai": ep.trang_thai, "bat_dau_luc": ep.bat_dau_luc, "ket_thuc_du_kien": ep.ket_thuc_du_kien,
            "tai_kham_luc": ep.tai_kham_luc, "noi_tai_kham": ep.noi_tai_kham, "ghi_chu_tai_kham": ep.ghi_chu_tai_kham}


# ---- API nội bộ cho module khác (không kiểm quyền; người gọi tự kiểm bằng identity.policy) ----
def get_episode_info(session: Session, ma_dot: UUID) -> dict:
    ep = repo.get_episode(session, ma_dot)
    if ep is None:
        raise NotFound("Không tìm thấy đợt theo dõi.")
    return _info(ep)


def get_open_episode_info(session: Session, ma_benh_nhan: UUID) -> dict | None:
    ep = repo.get_open_episode_for_patient(session, ma_benh_nhan)
    return _info(ep) if ep else None


def list_active_episodes(session: Session) -> list[dict]:
    """Đợt đang theo dõi (cho worker)."""
    return [_info(e) for e in repo.list_episodes_by_state(session, "dang_theo_doi")]


def get_active_plan_internal(session: Session, ma_dot: UUID) -> dict | None:
    """Kế hoạch da_duyet, không kiểm quyền (screening/worker)."""
    p = repo.get_approved_plan(session, ma_dot)
    return _plan_dict(p) if p else None


# ---- API có kiểm quyền ----
def get_active_plan(ctx: AuthContext, ma_dot: UUID, session: Session | None = None) -> dict | None:
    """Kế hoạch da_duyet của đợt: {"id","noi_dung","phien_ban",...} hoặc None nếu chưa có."""
    with _scope(session) as s:
        ep = get_episode_info(s, ma_dot)
        if not policy.can_read_episode(ctx, ma_benh_nhan=ep["ma_benh_nhan"], ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"]):
            raise Forbidden("Không có quyền xem kế hoạch của đợt này.")
        return get_active_plan_internal(s, ma_dot)


def get_episode(ctx: AuthContext, ma_dot: UUID, session: Session | None = None) -> dict:
    with _scope(session) as s:
        ep = get_episode_info(s, ma_dot)
        policy.ensure_can_read_episode(ctx, ma_benh_nhan=ep["ma_benh_nhan"], ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        return ep


def create_episode(ctx: AuthContext, data: EpisodeCreate, session: Session | None = None) -> dict:
    """Người có quyền `tiep_nhan` tạo đợt (nhap) + care_events(TAO_DOT) trong một giao dịch."""
    policy.ensure_extra(ctx, "tiep_nhan")
    with _scope(session) as s:
        if repo.get_open_episode_for_patient(s, data.ma_benh_nhan):
            raise Conflict("Bệnh nhân đã có đợt chưa kết thúc.")
        ep = repo.add_episode(
            s, ma_benh_nhan=data.ma_benh_nhan, ma_bac_si_phu_trach=data.ma_bac_si_phu_trach,
            nguoi_tao=ctx.user_id, ly_do_bat_dau=data.ly_do_bat_dau, trang_thai="nhap",
            ket_thuc_du_kien=data.ket_thuc_du_kien,
        )
        record_event(s, "TAO_DOT", ma_dot=ep.ma, nguoi_thuc_hien=ctx.user_id, chi_tiet={"ly_do_bat_dau": data.ly_do_bat_dau})
        return _info(ep)


def draft_plan(ctx: AuthContext, ma_dot: UUID, noi_dung: CarePlanContent, ly_do_thay_doi: str | None = None,
               session: Session | None = None) -> dict:
    """Bác sĩ phụ trách lưu bản nháp (phiên bản mới). Bản nháp không sinh nhắc (BR-02)."""
    with _scope(session) as s:
        ep = get_episode_info(s, ma_dot)
        policy.ensure_attending_doctor(ctx, ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        if ep["trang_thai"] == "da_ket_thuc":
            raise Conflict("Đợt đã kết thúc.")
        plan = repo.add_plan(s, ma_dot=ma_dot, phien_ban=repo.next_version(s, ma_dot), trang_thai="nhap",
                             noi_dung=noi_dung.to_json(), nguoi_tao=ctx.user_id, ly_do_thay_doi=ly_do_thay_doi)
        return _plan_dict(plan)


def approve_plan(ctx: AuthContext, ma_ke_hoach: UUID, session: Session | None = None) -> dict:
    """Duyệt bản nháp: bản da_duyet cũ -> da_thay_the cùng giao dịch; đợt nhap -> dang_theo_doi."""
    with _scope(session) as s:
        plan = repo.get_plan(s, ma_ke_hoach)
        if plan is None:
            raise NotFound("Không tìm thấy kế hoạch.")
        ep = repo.get_episode(s, plan.ma_dot)
        policy.ensure_attending_doctor(ctx, ma_bac_si_phu_trach=ep.ma_bac_si_phu_trach)
        if plan.trang_thai != "nhap":
            raise Conflict("Chỉ duyệt được bản nháp.")
        now = datetime.now(timezone.utc)
        repo.supersede_approved(s, plan.ma_dot)
        repo.approve(s, plan, ctx.user_id, now)
        if ep.trang_thai == "nhap":
            ep.trang_thai, ep.bat_dau_luc = "dang_theo_doi", now
        record_event(s, "DUYET_KE_HOACH", ma_dot=plan.ma_dot, nguoi_thuc_hien=ctx.user_id,
                     chi_tiet={"ma_ke_hoach": str(plan.ma), "phien_ban": plan.phien_ban})
        s.flush()
        return _plan_dict(plan)


def list_plans(ctx: AuthContext, ma_dot: UUID, session: Session | None = None) -> list[dict]:
    with _scope(session) as s:
        ep = get_episode_info(s, ma_dot)
        if ctx.role == "benh_nhan":
            raise Forbidden("Bệnh nhân chỉ xem kế hoạch đang hiệu lực.")
        policy.ensure_can_read_episode(ctx, ma_benh_nhan=ep["ma_benh_nhan"], ma_bac_si_phu_trach=ep["ma_bac_si_phu_trach"])
        return [_plan_dict(p) for p in repo.list_plans(s, ma_dot)]


def _attending_episode(ctx: AuthContext, s: Session, ma_dot: UUID):
    ep = repo.get_episode(s, ma_dot)
    if ep is None:
        raise NotFound("Không tìm thấy đợt theo dõi.")
    policy.ensure_attending_doctor(ctx, ma_bac_si_phu_trach=ep.ma_bac_si_phu_trach)
    if ep.trang_thai == "da_ket_thuc":
        raise Conflict("Đợt đã kết thúc.")
    return ep


def extend_episode(ctx: AuthContext, ma_dot: UUID, ket_thuc_du_kien: date, ly_do: str,
                   session: Session | None = None) -> dict:
    """Gia hạn đợt: bác sĩ phụ trách đặt `ket_thuc_du_kien` mới (phải sau ngày cũ) + care_events(GIA_HAN).
    Thuốc có `den_ngay` riêng không tự kéo dài: muốn kéo dài phải duyệt kế hoạch mới."""
    if not ly_do.strip():
        raise Invalid("Gia hạn cần lý do.")
    with _scope(session) as s:
        ep = _attending_episode(ctx, s, ma_dot)
        cu = ep.ket_thuc_du_kien
        if cu is not None and ket_thuc_du_kien <= cu:
            raise Invalid("Ngày kết thúc dự kiến mới phải sau ngày cũ.")
        ep.ket_thuc_du_kien = ket_thuc_du_kien
        record_event(s, "GIA_HAN", ma_dot=ma_dot, nguoi_thuc_hien=ctx.user_id, ly_do=ly_do,
                     chi_tiet={"ket_thuc_du_kien_cu": cu.isoformat() if cu else None,
                               "ket_thuc_du_kien_moi": ket_thuc_du_kien.isoformat()})
        s.flush()
        return _info(ep)


def follow_up_key_prefix(ma_dot: UUID) -> str:
    """Tiền tố khóa chống trùng của nhắc tái khám (dùng chung với worker W01)."""
    return f"taikham:{ma_dot}:"


def _apply_follow_up(s: Session, ep, data: FollowUpIn, nguoi_thuc_hien: UUID) -> None:
    luc = data.tai_kham_luc if data.tai_kham_luc.tzinfo else data.tai_kham_luc.replace(tzinfo=TZ)
    if luc <= datetime.now(timezone.utc):
        raise Invalid("Lịch tái khám phải ở tương lai.")
    cu = ep.tai_kham_luc
    if cu is not None and cu != luc and not (data.ly_do or "").strip():
        raise Invalid("Đổi lịch tái khám đã hẹn cần lý do.")
    n = 0
    if cu is not None and cu != luc:   # nhắc chưa gửi của lịch cũ bỏ đi; lịch sử đổi lịch nằm ở care_events
        n = notifications_service.drop_pending(s, follow_up_key_prefix(ep.ma))
    ep.tai_kham_luc = luc
    ep.noi_tai_kham = (data.noi_tai_kham or "").strip() or None
    ep.ghi_chu_tai_kham = (data.ghi_chu or "").strip() or None
    record_event(s, "DAT_LICH_TAI_KHAM", ma_dot=ep.ma, nguoi_thuc_hien=nguoi_thuc_hien, ly_do=data.ly_do,
                 chi_tiet={"tai_kham_luc_cu": cu.isoformat() if cu else None, "tai_kham_luc_moi": luc.isoformat(),
                           "noi_tai_kham": ep.noi_tai_kham, "nhac_da_bo": n})


def set_follow_up(ctx: AuthContext, ma_dot: UUID, data: FollowUpIn, session: Session | None = None) -> dict:
    """Bác sĩ phụ trách đặt / đổi lịch tái khám của đợt. Đổi lịch thì bỏ các nhắc chưa gửi của lịch cũ;
    W01 tự sinh nhắc mới (trước 3 ngày, 1 ngày, 2 giờ)."""
    with _scope(session) as s:
        ep = _attending_episode(ctx, s, ma_dot)
        _apply_follow_up(s, ep, data, ctx.user_id)
        s.flush()
        return _info(ep)


def cancel_follow_up(ctx: AuthContext, ma_dot: UUID, ly_do: str, session: Session | None = None) -> dict:
    """Hủy lịch tái khám (bác sĩ phụ trách) + bỏ nhắc chưa gửi + care_events(HUY_LICH_TAI_KHAM)."""
    if not ly_do.strip():
        raise Invalid("Hủy lịch tái khám cần lý do.")
    with _scope(session) as s:
        ep = _attending_episode(ctx, s, ma_dot)
        if ep.tai_kham_luc is None:
            raise Conflict("Đợt chưa có lịch tái khám.")
        cu = ep.tai_kham_luc
        ep.tai_kham_luc = ep.noi_tai_kham = ep.ghi_chu_tai_kham = None
        n = notifications_service.drop_pending(s, follow_up_key_prefix(ma_dot))
        record_event(s, "HUY_LICH_TAI_KHAM", ma_dot=ma_dot, nguoi_thuc_hien=ctx.user_id, ly_do=ly_do,
                     chi_tiet={"tai_kham_luc_cu": cu.isoformat(), "nhac_da_bo": n})
        s.flush()
        return _info(ep)


def end_episode(ctx: AuthContext, ma_dot: UUID, ly_do: str, session: Session | None = None) -> dict:
    """Kết thúc đợt (bác sĩ phụ trách), một giao dịch: đợt -> da_ket_thuc, đóng mọi hồ sơ còn mở,
    hủy thông báo CHO_GUI, ghi care_events(KET_THUC_DOT). Không đồng nghĩa dừng thuốc."""
    from src.modules.cases import service as cases_service  # import muộn: cases đã phụ thuộc care

    if not ly_do.strip():
        raise Invalid("Kết thúc đợt cần lý do.")
    with _scope(session) as s:
        ep = _attending_episode(ctx, s, ma_dot)
        truoc = ep.trang_thai
        ep.trang_thai, ep.ket_thuc_luc = "da_ket_thuc", datetime.now(timezone.utc)
        n_cases = cases_service.close_open_for_episode(s, ma_dot, ly_do, ctx.user_id)
        n_notif = notifications_service.cancel_pending_for_episode(s, ma_dot)
        record_event(s, "KET_THUC_DOT", ma_dot=ma_dot, nguoi_thuc_hien=ctx.user_id, ly_do=ly_do,
                     chi_tiet={"trang_thai_truoc": truoc, "ho_so_da_dong": n_cases, "thong_bao_da_huy": n_notif})
        s.flush()
        return _info(ep)


def change_attending_doctor(ctx: AuthContext, ma_dot: UUID, ma_bac_si: UUID, session: Session | None = None) -> dict:
    """Đổi bác sĩ phụ trách: bác sĩ đang phụ trách chuyển cho bác sĩ khác + care_events(DOI_BAC_SI)."""
    with _scope(session) as s:
        ep = _attending_episode(ctx, s, ma_dot)
        if ma_bac_si == ep.ma_bac_si_phu_trach:
            raise Invalid("Bác sĩ mới trùng bác sĩ hiện tại.")
        if repo.get_user_role(s, ma_bac_si) != "bac_si":
            raise Invalid("Người nhận phải là bác sĩ đang hoạt động.")
        cu = ep.ma_bac_si_phu_trach
        ep.ma_bac_si_phu_trach = ma_bac_si
        record_event(s, "DOI_BAC_SI", ma_dot=ma_dot, nguoi_thuc_hien=ctx.user_id,
                     chi_tiet={"bac_si_cu": str(cu), "bac_si_moi": str(ma_bac_si)})
        s.flush()
        return _info(ep)


# ---- Xuất viện: một giao dịch ----
def discharge(ctx: AuthContext, data: DischargeIn, session: Session | None = None) -> dict:
    """Bác sĩ chốt lúc xuất viện: (tạo hồ sơ) -> đợt (bác sĩ này phụ trách) -> kế hoạch -> duyệt -> (cấp tài khoản).

    Tất cả trong một giao dịch: lỗi ở bất kỳ bước nào thì không có gì được ghi. Ngưỡng và chỉ số nền
    do bác sĩ đặt (nguồn giấy ra viện); AI và bệnh nhân không đặt được.
    """
    from src.modules.identity import service as identity_service

    policy.ensure_role(ctx, "bac_si")
    plan = data.noi_dung
    if plan.chi_so_nen.pef is None and plan.chi_so_nen.spo2 is None:
        raise Invalid("Cần ít nhất một chỉ số nền (PEF hoặc SpO2) để sàng lọc.")
    if not any(t.cach_dung == "khi_can" for t in plan.thuoc):
        raise Invalid("Kế hoạch cần ít nhất một thuốc cắt cơn (khi_can) cho hướng dẫn khẩn cấp.")
    if not plan.huong_dan_hanh_dong.do:
        raise Invalid("Cần hướng dẫn vùng đỏ.")
    now = datetime.now(timezone.utc)
    plan = plan.model_copy(update={"chi_so_nen": plan.chi_so_nen.model_copy(update={
        "nguon": plan.chi_so_nen.nguon or "giay_ra_vien",
        "xac_nhan_luc": plan.chi_so_nen.xac_nhan_luc or now.isoformat()})})

    with _scope(session) as s:
        if data.benh_nhan_moi is not None:
            nb = data.benh_nhan_moi
            ma_bn = identity_service.create_patient_record(s, ma_benh_nhan=nb.ma_benh_nhan, ho_ten=nb.ho_ten,
                                                           ngay_sinh=nb.ngay_sinh, so_dien_thoai=nb.so_dien_thoai)
        else:
            ma_bn = identity_service.find_patient_id(s, ma=data.ma_benh_nhan)
            if ma_bn is None:
                raise NotFound("Không tìm thấy hồ sơ bệnh nhân.")
        if repo.get_open_episode_for_patient(s, ma_bn):
            raise Conflict("Bệnh nhân đã có đợt chưa kết thúc.")
        ep = repo.add_episode(s, ma_benh_nhan=ma_bn, ma_bac_si_phu_trach=ctx.user_id, nguoi_tao=ctx.user_id,
                              ly_do_bat_dau="SAU_XUAT_VIEN", trang_thai="nhap", ket_thuc_du_kien=data.ket_thuc_du_kien)
        record_event(s, "TAO_DOT", ma_dot=ep.ma, nguoi_thuc_hien=ctx.user_id,
                     chi_tiet={"ly_do_bat_dau": "SAU_XUAT_VIEN", "nguon": "xuat_vien"})
        draft = draft_plan(ctx, ep.ma, plan, "Kế hoạch lúc xuất viện", session=s)
        approved = approve_plan(ctx, draft["id"], session=s)
        if data.tai_kham is not None:
            _apply_follow_up(s, ep, data.tai_kham, ctx.user_id)
        account = identity_service.issue_patient_account(s, ma_bn, data.ten_dang_nhap) if data.ten_dang_nhap else None
        s.flush()
        return {"ma_benh_nhan": ma_bn, "episode": _info(ep), "plan": approved, "tai_khoan": account}


def list_my_episodes(ctx: AuthContext, session: Session | None = None) -> list[dict]:
    from src.modules.identity import service as identity_service

    policy.ensure_role(ctx, "bac_si")
    with _scope(session) as s:
        return [{**_info(ep), "benh_nhan": identity_service.patient_brief(s, ep.ma_benh_nhan)}
                for ep in repo.list_episodes_by_doctor(s, ctx.user_id)]
