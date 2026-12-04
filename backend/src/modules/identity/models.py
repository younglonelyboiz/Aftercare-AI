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

class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("vai_tro IN ('benh_nhan','dieu_duong','bac_si','quan_tri_vien')", name="ck_users_vai_tro"),
    )
    ma: Mapped[uuid.UUID] = pk()
    ten_dang_nhap: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    mat_khau_bam: Mapped[str] = mapped_column(Text, nullable=False)
    ten_hien_thi: Mapped[str] = mapped_column(String, nullable=False)
    vai_tro: Mapped[str] = mapped_column(String, nullable=False)
    quyen_bo_sung: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    dang_hoat_dong: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("true"))
    tao_luc: Mapped[datetime] = created()


class Patient(Base):
    __tablename__ = "patients"
    ma: Mapped[uuid.UUID] = pk()
    ma_tai_khoan: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"), unique=True)
    ma_benh_nhan: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    ho_ten: Mapped[str] = mapped_column(String, nullable=False)
    ngay_sinh: Mapped[date | None] = mapped_column(Date)
    so_dien_thoai: Mapped[str | None] = mapped_column(String)
    tao_luc: Mapped[datetime] = created()
