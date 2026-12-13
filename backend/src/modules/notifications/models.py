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

class Notification(Base):
    __tablename__ = "notifications"
    __table_args__ = (
        CheckConstraint(
            "loai IN ('nhac_thuoc','nhac_theo_doi','ho_so_moi','ket_thuc_dot','tin_nhan_moi','nhac_tai_kham')", name="ck_notifications_loai"
        ),
        CheckConstraint("trang_thai IN ('CHO_GUI','DA_GUI','DA_HUY')", name="ck_notifications_trang_thai"),
        Index("ix_notifications_nguoi_nhan_da_doc", "nguoi_nhan", "da_doc_luc"),
    )
    ma: Mapped[uuid.UUID] = pk()
    nguoi_nhan: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.ma"), nullable=False)
    ma_dot: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_episodes.ma"))
    ma_ho_so: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_cases.ma"))
    loai: Mapped[str] = mapped_column(String, nullable=False)
    noi_dung: Mapped[str] = mapped_column(Text, nullable=False)
    du_kien_gui: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    khoa_chong_trung: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String, nullable=False)
    da_doc_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tao_luc: Mapped[datetime] = created()
