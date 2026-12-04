"""Ghi care_events (A11): chỉ thêm, không sửa."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.models import CareEvent


def record_event(
    session: Session,
    loai: str,
    *,
    ma_dot: UUID,
    ma_ho_so: UUID | None = None,
    nguoi_thuc_hien: UUID | None = None,
    loai_tac_nhan: str | None = None,
    chi_tiet: dict[str, Any] | None = None,
    ly_do: str | None = None,
) -> CareEvent:
    """`loai` -> cột loai_su_kien. Tác nhân mặc định: nguoi_dung nếu có người thực hiện, ngược lại he_thong."""
    event = CareEvent(
        ma_dot=ma_dot,
        ma_ho_so=ma_ho_so,
        nguoi_thuc_hien=nguoi_thuc_hien,
        loai_tac_nhan=loai_tac_nhan or ("nguoi_dung" if nguoi_thuc_hien else "he_thong"),
        loai_su_kien=loai,
        chi_tiet=chi_tiet or {},
        ly_do=ly_do,
    )
    session.add(event)
    return event
