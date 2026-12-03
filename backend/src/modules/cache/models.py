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

class QueryCacheEntry(Base):
    __tablename__ = "query_cache_entries"
    __table_args__ = (
        Index(
            "ix_query_cache_embedding_hnsw", "embedding", postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
        Index(
            "ix_query_cache_source_snapshot_gin", "source_snapshot",
            postgresql_using="gin", postgresql_ops={"source_snapshot": "jsonb_path_ops"},
        ),
    )
    ma: Mapped[uuid.UUID] = pk()
    khoa_exact: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    cau_hoi_chuan_hoa: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[Any] = mapped_column(Vector(1024), nullable=False)
    intent: Mapped[str] = mapped_column(String, nullable=False)
    ngon_ngu: Mapped[str] = mapped_column(String, nullable=False)
    cau_tra_loi: Mapped[str] = mapped_column(Text, nullable=False)
    source_snapshot: Mapped[list[Any]] = mapped_column(JSONB, nullable=False)
    versions: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    so_lan_hit: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))
    het_han_luc: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    vo_hieu_luc: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tao_luc: Mapped[datetime] = created()
