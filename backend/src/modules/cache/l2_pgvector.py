"""L2 — semantic cache trên pgvector, bảng `query_cache_entries` (ADR-001).

KHUNG: chưa hiện thực, luôn MISS. Khi làm: top-3 theo cosine cùng intent+versions
→ entity/question-class/negation guard → NLI hai chiều.
"""
from __future__ import annotations

from src.modules.cache.schemas import CacheCandidate, CacheEntry, NormalizedQuery


class PgSemanticCache:
    def __init__(self, session_factory=None, embedder=None, entity_guard=None, nli_checker=None,
                 threshold: float = 0.92) -> None:
        self._session_factory = session_factory
        self._embedder = embedder
        self._entity_guard = entity_guard
        self._nli = nli_checker
        self._threshold = threshold

    def get(self, q: NormalizedQuery) -> CacheCandidate | None:
        return None  # TODO(ADR-001)

    def put(self, entry: CacheEntry) -> None:
        return None  # TODO(ADR-001)

    def invalidate_document(self, ma_tai_lieu: str) -> None:
        return None  # TODO: đánh dấu entry có source_snapshot chứa tài liệu
