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

class CareCase(Base):
    __tablename__ = "care_cases"
    __table_args__ = (
        CheckConstraint("num_nonnulls(ma_sang_loc, ma_tin_nhan) <= 1", name="ck_care_cases_one_source"),
        CheckConstraint(
            "loai_viec IN ('canh_bao','yeu_cau_lien_he','ho_tro_cham_soc')", name="ck_care_cases_loai_viec"
        ),
        CheckConstraint(
            "trang_thai IN ('CHO_NHAN','DANG_XU_LY','CHO_BAC_SI','HOAN_TAT','DA_HUY')",
            name="ck_care_cases_trang_thai",
        ),
        Index(
            "ix_care_cases_open", "trang_thai", "uu_tien",
            postgresql_where=text("trang_thai <> 'HOAN_TAT'"),
        ),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_dot: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_episodes.ma"), nullable=False)
    loai_viec: Mapped[str] = mapped_column(String, nullable=False)
    uu_tien: Mapped[str] = mapped_column(String, nullable=False)
    trang_thai: Mapped[str] = mapped_column(String, nullable=False)
    khoa_chuyen_ho_tro: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    ma_sang_loc: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("screening_results.ma"))
    ma_tin_nhan: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("chat_messages.ma"))
    nguoi_xu_ly_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"))
    nhan_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    huong_dan_tiep_theo: Mapped[str | None] = mapped_column(Text)
    han_hoan_tat: Mapped[date | None] = mapped_column(Date)
    quyet_dinh_bac_si: Mapped[str | None] = mapped_column(Text)
    bac_si_quyet_dinh_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ma_ke_hoach_moi: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_plans.ma"))
    ket_qua_dong: Mapped[str | None] = mapped_column(Text)
    dong_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tao_luc: Mapped[datetime] = created()
