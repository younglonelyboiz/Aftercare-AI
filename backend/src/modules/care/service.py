"""Public API của care (A03): đợt theo dõi và kế hoạch chăm sóc."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.db import UnitOfWork
from src.core.errors import Conflict, Forbidden, NotFound
from src.core.events import record_event
from src.core.security import AuthContext
from src.modules.care import repository as repo
from src.modules.care.models import CarePlan
from src.modules.care.schemas import CarePlanContent, EpisodeCreate, PlanOut
from src.modules.identity import policy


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
            "trang_thai": ep.trang_thai, "bat_dau_luc": ep.bat_dau_luc, "ket_thuc_du_kien": ep.ket_thuc_du_kien}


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


def extend_episode(ctx: AuthContext, ma_dot: UUID, ket_thuc_du_kien, ly_do: str):
    """Gia hạn đợt (bác sĩ phụ trách, ghi GIA_HAN). TODO."""
    raise NotImplementedError("TODO")


def end_episode(ctx: AuthContext, ma_dot: UUID, ly_do: str):
    """Kết thúc đợt (bác sĩ phụ trách, ghi KET_THUC_DOT). TODO."""
    raise NotImplementedError("TODO")


def change_attending_doctor(ctx: AuthContext, ma_dot: UUID, ma_bac_si: UUID):
    """Đổi bác sĩ phụ trách (ghi DOI_BAC_SI). TODO."""
    raise NotImplementedError("TODO")
