from __future__ import annotations

from datetime import datetime
from uuid import UUID

from sqlalchemy import bindparam, case, select, text, update
from sqlalchemy.orm import Session

from src.modules.cases.models import CareCase

_PRIORITY = case((CareCase.uu_tien == "KHAN", 0), (CareCase.uu_tien == "CAO", 1), else_=2)


def get(session: Session, ma: UUID) -> CareCase | None:
    return session.get(CareCase, ma)


def get_by_key(session: Session, khoa: str) -> CareCase | None:
    return session.scalar(select(CareCase).where(CareCase.khoa_chuyen_ho_tro == khoa))


def add(session: Session, **kw) -> CareCase:
    c = CareCase(**kw)
    session.add(c)
    session.flush()
    return c


def list_open(session: Session, trang_thai: tuple[str, ...] = ("CHO_NHAN", "DANG_XU_LY", "CHO_BAC_SI"),
              limit: int = 100) -> list[CareCase]:
    return list(session.scalars(
        select(CareCase).where(CareCase.trang_thai.in_(trang_thai)).order_by(_PRIORITY, CareCase.tao_luc).limit(limit)))


def claim(session: Session, ma: UUID, nguoi: UUID, at: datetime) -> bool:
    """Nhận việc nguyên tử: chỉ một người thành công."""
    res = session.execute(
        update(CareCase).where(CareCase.ma == ma, CareCase.trang_thai == "CHO_NHAN", CareCase.nguoi_xu_ly_id.is_(None))
        .values(nguoi_xu_ly_id=nguoi, trang_thai="DANG_XU_LY", nhan_luc=at))
    return res.rowcount == 1


def list_open_for_episode(session: Session, ma_dot: UUID) -> list[CareCase]:
    return list(session.scalars(
        select(CareCase).where(CareCase.ma_dot == ma_dot,
                               CareCase.trang_thai.in_(("CHO_NHAN", "DANG_XU_LY", "CHO_BAC_SI")))))


def screening_reasons(session: Session, ids: list[UUID]) -> dict[UUID, dict]:
    """ly_do (JSONB) của các kết quả sàng lọc mà hồ sơ trỏ tới; đọc thẳng bảng để module cases không phụ thuộc screening."""
    if not ids:
        return {}
    q = text("SELECT ma, ket_qua, ly_do FROM screening_results WHERE ma IN :ids").bindparams(
        bindparam("ids", expanding=True))
    return {r.ma: {"ket_qua": r.ket_qua, "ly_do": r.ly_do} for r in session.execute(q, {"ids": ids})}


def chat_sources(session: Session, ids: list[UUID]) -> dict[UUID, dict]:
    """Nội dung + intent của tin nhắn chat đã mở hồ sơ."""
    if not ids:
        return {}
    q = text("SELECT ma, noi_dung, intent FROM chat_messages WHERE ma IN :ids").bindparams(
        bindparam("ids", expanding=True))
    return {r.ma: {"noi_dung": r.noi_dung, "intent": r.intent} for r in session.execute(q, {"ids": ids})}
