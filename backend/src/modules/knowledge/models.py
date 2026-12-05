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

class KnowledgeDocument(Base):
    __tablename__ = "knowledge_documents"
    __table_args__ = (
        UniqueConstraint("khoa_tai_lieu", "nhan_phien_ban", name="uq_knowledge_documents_khoa_phien_ban"),
        CheckConstraint(
            "trang_thai IN ('NHAP','DA_DUYET','THU_HOI','HET_HIEU_LUC')", name="ck_knowledge_documents_trang_thai"
        ),
        CheckConstraint("trang_thai_xu_ly IN ('DANG_XU_LY','XONG','LOI')",
                        name="ck_knowledge_documents_trang_thai_xu_ly"),
    )
    ma: Mapped[uuid.UUID] = pk()
    khoa_tai_lieu: Mapped[str] = mapped_column(String, nullable=False)
    nhan_phien_ban: Mapped[str] = mapped_column(String, nullable=False)
    dia_chi_nguon: Mapped[str | None] = mapped_column(Text)
    ma_bam_noi_dung: Mapped[str | None] = mapped_column(String)
    trang_thai: Mapped[str] = mapped_column(String, nullable=False)
    phien_duyet: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    nguoi_duyet: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.ma"))
    duyet_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tao_luc: Mapped[datetime] = created()
    # Tài liệu admin tải lên (0002): tên hiển thị = document_name của chunk; tiến trình PDF -> vector.
    ten_tai_lieu: Mapped[str | None] = mapped_column(Text)
    ten_file: Mapped[str | None] = mapped_column(Text)
    trang_thai_xu_ly: Mapped[str] = mapped_column(String, nullable=False, server_default=text("'XONG'"))
    loi_xu_ly: Mapped[str | None] = mapped_column(Text)
    so_chunk: Mapped[int | None] = mapped_column(Integer)


class MedicalKnowledgeChunk(Base):
    """Bảng cũ (ingestion RAG), giữ nguyên schema. Ghi chỉ qua luồng admin tải PDF (repository.insert_chunks)."""

    __tablename__ = "medical_knowledge_chunks"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chunk_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(1024))
    document_name: Mapped[str | None] = mapped_column(Text)
    knowledge_store: Mapped[str | None] = mapped_column(String(64))
    safety_tier: Mapped[str | None] = mapped_column(String(64))
    section_title: Mapped[str | None] = mapped_column(Text)
    citation: Mapped[str | None] = mapped_column(Text)
    page_index: Mapped[int | None] = mapped_column(Integer)
    pdf_page: Mapped[int | None] = mapped_column(Integer)
    printed_page: Mapped[int | None] = mapped_column(Integer)
    document_tag: Mapped[str | None] = mapped_column(String(50))
    has_table: Mapped[bool | None] = mapped_column(Boolean)
    char_count: Mapped[int | None] = mapped_column(Integer)
    # thuộc tính Python `meta` vì `metadata` bị DeclarativeBase giữ chỗ
    meta: Mapped[dict[str, Any] | None] = mapped_column("metadata", JSONB)


class KnowledgeChunkLink(Base):
    __tablename__ = "knowledge_chunk_links"
    __table_args__ = (
        UniqueConstraint("ma_tai_lieu", "chunk_id", name="uq_knowledge_chunk_links_tai_lieu_chunk"),
        Index("ix_knowledge_chunk_links_chunk_id", "chunk_id"),
    )
    ma: Mapped[uuid.UUID] = pk()
    ma_tai_lieu: Mapped[uuid.UUID] = mapped_column(ForeignKey("knowledge_documents.ma"), nullable=False)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("medical_knowledge_chunks.chunk_id"), nullable=False)
    ma_bam_luc_lien_ket: Mapped[str] = mapped_column(String, nullable=False)
