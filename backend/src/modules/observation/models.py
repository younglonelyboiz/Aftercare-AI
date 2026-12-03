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

class Observation(Base):
    __tablename__ = "observations"
    __table_args__ = (
        UniqueConstraint("nguoi_gui", "khoa_chong_trung", name="uq_observations_chong_trung"),
        CheckConstraint("loai IN ('checkin','symptom')", name="ck_observations_loai"),
        CheckConstraint("nguon IN ('form','chat')", name="ck_observations_nguon"),
        Index("ix_observations_dot_tao_luc", "ma_dot", "tao_luc"),
        Index("ix_observations_dot_loai_ngay", "ma_dot", "loai", "ngay_lich"),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_dot: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_episodes.ma"), nullable=False)
    ma_ke_hoach: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_plans.ma"))
    nguoi_gui: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.ma"), nullable=False)
    loai: Mapped[str] = mapped_column(String, nullable=False)
    nguon: Mapped[str] = mapped_column(String, nullable=False)
    du_lieu: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    loi_ke_goc: Mapped[str | None] = mapped_column(Text)
    ma_tin_nhan_goc: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_messages.ma"))
    ma_ban_truoc: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("observations.ma"), unique=True)
    ngay_lich: Mapped[date | None] = mapped_column(Date)
    quan_sat_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    khoa_chong_trung: Mapped[str] = mapped_column(String, nullable=False)
    ma_bam_noi_dung: Mapped[str] = mapped_column(String, nullable=False)
    tao_luc: Mapped[datetime] = created()


class MedicationLog(Base):
    __tablename__ = "medication_logs"
    __table_args__ = (
        UniqueConstraint("nguoi_gui", "khoa_chong_trung", name="uq_medication_logs_chong_trung"),
        CheckConstraint("cach_dung IN ('theo_lich','khi_can')", name="ck_medication_logs_cach_dung"),
        Index(
            "uq_medication_logs_scheduled", "ma_dot", "med_key", "ngay_du_kien", "gio_du_kien",
            unique=True, postgresql_where=text("cach_dung = 'theo_lich'"),
        ),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_dot: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_episodes.ma"), nullable=False)
    ma_ke_hoach: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_plans.ma"), nullable=False)
    nguoi_gui: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.ma"), nullable=False)
    med_key: Mapped[str] = mapped_column(String, nullable=False)
    cach_dung: Mapped[str] = mapped_column(String, nullable=False)
    ngay_du_kien: Mapped[date | None] = mapped_column(Date)
    gio_du_kien: Mapped[str | None] = mapped_column(String)
    dung_thuc_te_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ma_observation: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("observations.ma"))
    khoa_chong_trung: Mapped[str] = mapped_column(String, nullable=False)
    ma_bam_noi_dung: Mapped[str] = mapped_column(String, nullable=False)
    tao_luc: Mapped[datetime] = created()
