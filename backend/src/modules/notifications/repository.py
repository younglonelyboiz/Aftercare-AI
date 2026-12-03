from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.modules.notifications.models import Notification


def get_by_key(session: Session, khoa: str) -> Notification | None:
    return session.scalar(select(Notification).where(Notification.khoa_chong_trung == khoa))


def get(session: Session, ma: UUID) -> Notification | None:
    return session.get(Notification, ma)


def add(session: Session, **kw) -> Notification:
    n = Notification(**kw)
    session.add(n)
    session.flush()
    return n


def list_for_user(session: Session, nguoi_nhan: UUID, chi_chua_doc: bool = False, limit: int = 50) -> list[Notification]:
    q = select(Notification).where(Notification.nguoi_nhan == nguoi_nhan, Notification.trang_thai != "DA_HUY")
    if chi_chua_doc:
        q = q.where(Notification.da_doc_luc.is_(None))
    return list(session.scalars(q.order_by(Notification.du_kien_gui.desc()).limit(limit)))


def list_due(session: Session, now: datetime, limit: int = 200) -> list[Notification]:
    return list(session.scalars(
        select(Notification).where(Notification.trang_thai == "CHO_GUI", Notification.du_kien_gui <= now)
        .order_by(Notification.du_kien_gui).limit(limit)))
