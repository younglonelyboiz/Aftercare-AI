from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import delete, select, update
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


def cancel_pending(session: Session, *, khoa_prefix: str | None = None, ma_dot: UUID | None = None) -> int:
    """CHO_GUI -> DA_HUY theo tiền tố khóa chống trùng hoặc theo đợt. Trả số dòng đã hủy."""
    q = update(Notification).where(Notification.trang_thai == "CHO_GUI")
    if khoa_prefix is not None:
        q = q.where(Notification.khoa_chong_trung.startswith(khoa_prefix, autoescape=True))
    if ma_dot is not None:
        q = q.where(Notification.ma_dot == ma_dot)
    res = session.execute(q.values(trang_thai="DA_HUY").execution_options(synchronize_session=False))
    return res.rowcount


def delete_pending(session: Session, *, khoa_prefix: str) -> int:
    """Xóa thông báo CHO_GUI (người nhận chưa thấy) theo tiền tố khóa chống trùng. Trả số dòng đã xóa."""
    res = session.execute(delete(Notification).where(
        Notification.trang_thai == "CHO_GUI",
        Notification.khoa_chong_trung.startswith(khoa_prefix, autoescape=True)).execution_options(synchronize_session=False))
    return res.rowcount
