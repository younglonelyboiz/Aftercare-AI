from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import func, select, text, update
from sqlalchemy.orm import Session

from src.modules.care.models import CareEpisode, CarePlan


def get_episode(session: Session, ma: UUID) -> CareEpisode | None:
    return session.get(CareEpisode, ma)


def get_open_episode_for_patient(session: Session, ma_benh_nhan: UUID) -> CareEpisode | None:
    return session.scalar(
        select(CareEpisode).where(CareEpisode.ma_benh_nhan == ma_benh_nhan, CareEpisode.trang_thai != "da_ket_thuc")
    )


def list_episodes_by_state(session: Session, trang_thai: str) -> list[CareEpisode]:
    return list(session.scalars(select(CareEpisode).where(CareEpisode.trang_thai == trang_thai)))


def list_episodes_by_doctor(session: Session, ma_bac_si: UUID) -> list[CareEpisode]:
    return list(session.scalars(select(CareEpisode).where(CareEpisode.ma_bac_si_phu_trach == ma_bac_si)
                                .order_by(CareEpisode.tao_luc.desc())))


def add_episode(session: Session, **kw) -> CareEpisode:
    ep = CareEpisode(**kw)
    session.add(ep)
    session.flush()
    return ep


def get_approved_plan(session: Session, ma_dot: UUID) -> CarePlan | None:
    return session.scalar(select(CarePlan).where(CarePlan.ma_dot == ma_dot, CarePlan.trang_thai == "da_duyet"))


def get_plan(session: Session, ma: UUID) -> CarePlan | None:
    return session.get(CarePlan, ma)


def list_plans(session: Session, ma_dot: UUID) -> list[CarePlan]:
    return list(session.scalars(select(CarePlan).where(CarePlan.ma_dot == ma_dot).order_by(CarePlan.phien_ban)))


def next_version(session: Session, ma_dot: UUID) -> int:
    return (session.scalar(select(func.max(CarePlan.phien_ban)).where(CarePlan.ma_dot == ma_dot)) or 0) + 1


def add_plan(session: Session, **kw) -> CarePlan:
    plan = CarePlan(**kw)
    session.add(plan)
    session.flush()
    return plan


def supersede_approved(session: Session, ma_dot: UUID) -> None:
    """Chuyển bản da_duyet cũ sang da_thay_the (flush trước khi duyệt bản mới để không vi phạm partial unique)."""
    session.execute(
        update(CarePlan).where(CarePlan.ma_dot == ma_dot, CarePlan.trang_thai == "da_duyet")
        .values(trang_thai="da_thay_the")
    )
    session.flush()


def approve(session: Session, plan: CarePlan, bac_si: UUID, at: datetime) -> None:
    plan.trang_thai, plan.bac_si_duyet, plan.duyet_luc = "da_duyet", bac_si, at
    session.flush()


def get_user_role(session: Session, ma_user: UUID) -> str | None:
    """Vai trò của tài khoản đang hoạt động (SQL thô: không import models của identity)."""
    return session.scalar(text("SELECT vai_tro FROM users WHERE ma = :m AND dang_hoat_dong"), {"m": ma_user})
