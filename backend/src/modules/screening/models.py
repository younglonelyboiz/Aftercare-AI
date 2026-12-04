from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, ForeignKey, Index, Integer, String, Text,
    UniqueConstraint, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from src.core.db import Base

NOW = func.now()


def pk() -> Mapped[uuid.UUID]:
    return mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


def created() -> Mapped[datetime]:
    return mapped_column(DateTime(timezone=True), nullable=False, server_default=NOW)

class ScreeningResult(Base):
    __tablename__ = "screening_results"
    __table_args__ = (
        UniqueConstraint("ma_observation", "lan_danh_gia", name="uq_screening_obs_lan"),
        CheckConstraint("ket_qua IN ('XANH','VANG','DO','CHUA_DU_DU_LIEU')", name="ck_screening_ket_qua"),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_observation: Mapped[uuid.UUID] = mapped_column(ForeignKey("observations.ma"), nullable=False)
    lan_danh_gia: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    rule_version: Mapped[str] = mapped_column(String, nullable=False)
    ket_qua: Mapped[str] = mapped_column(String, nullable=False)
    ly_do: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    huong_dan_khan: Mapped[str | None] = mapped_column(Text)
    tao_luc: Mapped[datetime] = created()
