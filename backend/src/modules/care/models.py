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

class CareEpisode(Base):
    __tablename__ = "care_episodes"
    __table_args__ = (
        CheckConstraint("ly_do_bat_dau IN ('SAU_XUAT_VIEN','SAU_TAI_KHAM')", name="ck_care_episodes_ly_do"),
        CheckConstraint("trang_thai IN ('nhap','dang_theo_doi','da_ket_thuc')", name="ck_care_episodes_trang_thai"),
        Index(
            "uq_care_episodes_open_per_patient", "ma_benh_nhan", unique=True,
            postgresql_where=text("trang_thai <> 'da_ket_thuc'"),
        ),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_benh_nhan: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.ma"), nullable=False)
    ma_bac_si_phu_trach: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.ma"), nullable=False)
    nguoi_tao: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.ma"), nullable=False)
    ly_do_bat_dau: Mapped[str] = mapped_column(String, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String, nullable=False)
    bat_dau_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ket_thuc_du_kien: Mapped[date | None] = mapped_column(Date)
    ket_thuc_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Lịch tái khám sắp tới (một lịch mỗi đợt; đổi lịch ghi care_events DAT_LICH_TAI_KHAM)
    tai_kham_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    noi_tai_kham: Mapped[str | None] = mapped_column(Text)
    ghi_chu_tai_kham: Mapped[str | None] = mapped_column(Text)
    tao_luc: Mapped[datetime] = created()


class CarePlan(Base):
    __tablename__ = "care_plans"
    __table_args__ = (
        UniqueConstraint("ma_dot", "phien_ban", name="uq_care_plans_dot_phien_ban"),
        CheckConstraint("trang_thai IN ('nhap','da_duyet','da_thay_the')", name="ck_care_plans_trang_thai"),
        Index(
            "uq_care_plans_one_approved", "ma_dot", unique=True,
            postgresql_where=text("trang_thai = 'da_duyet'"),
        ),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_dot: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_episodes.ma"), nullable=False)
    phien_ban: Mapped[int] = mapped_column(Integer, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String, nullable=False)
    noi_dung: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    nguoi_tao: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.ma"), nullable=False)
    bac_si_duyet: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"))
    duyet_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ly_do_thay_doi: Mapped[str | None] = mapped_column(Text)
    tao_luc: Mapped[datetime] = created()
