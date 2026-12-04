"""Bảng thuộc core: care_events (A11)."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.core.db import Base


class CareEvent(Base):
    __tablename__ = "care_events"
    __table_args__ = (
        CheckConstraint("loai_tac_nhan IN ('nguoi_dung','he_thong')", name="ck_care_events_tac_nhan"),
    )

    ma: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    ma_dot: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_episodes.ma"), nullable=False)
    ma_ho_so: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_cases.ma"))
    nguoi_thuc_hien: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"))
    loai_tac_nhan: Mapped[str] = mapped_column(String, nullable=False)
    loai_su_kien: Mapped[str] = mapped_column(String, nullable=False)
    chi_tiet: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    ly_do: Mapped[str | None] = mapped_column(Text)
    xay_ra_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
