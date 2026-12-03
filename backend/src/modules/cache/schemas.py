"""Đối tượng giá trị của A16 Query Cache (ADR-001)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class NormalizedQuery:
    text: str  # câu đã chuẩn hóa (bỏ dấu, viết thường, gộp khoảng trắng)
    query_hash: str
    intent: str
    versions: dict[str, str] = field(default_factory=dict)
    embedding: tuple[float, ...] | None = None  # tính ở L2, tái dùng cho A13 khi MISS
    raw_text: str = ""  # câu gốc (giữ dấu) — Guard v3 và embedding bge-m3 dùng dạng này, như benchmark


@dataclass(frozen=True)
class CacheCandidate:
    entry_id: str
    layer: Literal["L1", "L2"]
    response: str
    citations: tuple[dict[str, Any], ...]
    source_snapshot: dict[str, Any]
    score: float = 1.0


@dataclass(frozen=True)
class CacheHit:
    candidate: CacheCandidate


@dataclass(frozen=True)
class CacheEntry:
    query: NormalizedQuery
    response: str
    citations: tuple[dict[str, Any], ...]
    source_snapshot: dict[str, Any]
