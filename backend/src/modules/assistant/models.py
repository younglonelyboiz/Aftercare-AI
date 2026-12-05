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

class ChatConversation(Base):
    __tablename__ = "chat_conversations"
    ma: Mapped[uuid.UUID] = pk()
    ma_benh_nhan: Mapped[uuid.UUID] = mapped_column(ForeignKey("patients.ma"), nullable=False)
    ma_dot: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_episodes.ma"))
    tieu_de: Mapped[str] = mapped_column(String, nullable=False)
    tao_luc: Mapped[datetime] = created()


class ChatMessage(Base):
    __tablename__ = "chat_messages"
    __table_args__ = (
        UniqueConstraint("ma_hoi_thoai", "thu_tu", name="uq_chat_messages_hoi_thoai_thu_tu"),
        CheckConstraint("vai_tro_nguoi_gui IN ('benh_nhan','tro_ly','nhan_vien')", name="ck_chat_messages_vai_tro"),
        CheckConstraint("(vai_tro_nguoi_gui = 'nhan_vien') = (nguoi_gui_id IS NOT NULL)", name="ck_chat_messages_nhan_vien"),
        Index("ix_chat_messages_ma_ho_so", "ma_ho_so"),
        CheckConstraint(
            "intent IS NULL OR intent IN ('kien_thuc_chung','ca_nhan_ke_hoach','bao_trieu_chung','khan_cap','ngoai_pham_vi')",
            name="ck_chat_messages_intent",
        ),
        CheckConstraint(
            "trang_thai_an_toan IN ('DUOC_PHEP','CAN_LAM_RO','BI_CHAN','LOI_KIEM_TRA')",
            name="ck_chat_messages_an_toan",
        ),
        CheckConstraint(
            "cache_layer IS NULL OR cache_layer IN ('L1','L2','MISS','BO_QUA')", name="ck_chat_messages_cache_layer"
        ),
        CheckConstraint(
            "plan_cache IS NULL OR plan_cache IN ('HIT','MISS','BO_QUA')", name="ck_chat_messages_plan_cache"
        ),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_hoi_thoai: Mapped[uuid.UUID] = mapped_column(ForeignKey("chat_conversations.ma"), nullable=False)
    thu_tu: Mapped[int] = mapped_column(Integer, nullable=False)
    vai_tro_nguoi_gui: Mapped[str] = mapped_column(String, nullable=False)
    noi_dung: Mapped[str] = mapped_column(Text, nullable=False)
    intent: Mapped[str | None] = mapped_column(String)
    trang_thai_an_toan: Mapped[str] = mapped_column(String, nullable=False)
    cache_layer: Mapped[str | None] = mapped_column(String)
    plan_cache: Mapped[str | None] = mapped_column(String)
    citations: Mapped[list[Any]] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    guard_result: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    do_tre_ms: Mapped[int | None] = mapped_column(Integer)
    ma_ke_hoach_ngu_canh: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_plans.ma"))
    ai_trace_id: Mapped[str | None] = mapped_column(String)
    nguoi_gui_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"))   # chỉ tin nhan_vien
    ma_ho_so: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_cases.ma"))  # tin trao đổi theo hồ sơ ca
    tao_luc: Mapped[datetime] = created()


class AiSummary(Base):
    __tablename__ = "ai_summaries"
    __table_args__ = (
        CheckConstraint("muc_dich IN ('tom_tat_ho_so','tom_tat_dot')", name="ck_ai_summaries_muc_dich"),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_dot: Mapped[uuid.UUID] = mapped_column(ForeignKey("care_episodes.ma"), nullable=False)
    ma_ho_so: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("care_cases.ma"))
    muc_dich: Mapped[str] = mapped_column(String, nullable=False)
    noi_dung_ai: Mapped[str] = mapped_column(Text, nullable=False)
    source_refs: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    nguoi_kiem_tra: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"))
    kiem_tra_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    noi_dung_da_kiem_tra: Mapped[str | None] = mapped_column(Text)
    ai_trace_id: Mapped[str | None] = mapped_column(String)
    tao_luc: Mapped[datetime] = created()
