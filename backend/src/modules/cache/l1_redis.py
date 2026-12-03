"""L1 — exact match trên Redis (ADR-001). KHUNG: chưa hiện thực, luôn MISS."""
from __future__ import annotations

from src.modules.cache.schemas import CacheCandidate, CacheEntry, NormalizedQuery


class RedisExactCache:
    def __init__(self, redis_client=None, ttl_seconds: int = 3600) -> None:
        self._redis = redis_client
        self._ttl = ttl_seconds

    def get(self, q: NormalizedQuery) -> CacheCandidate | None:
        return None  # TODO(ADR-001): GET theo q.query_hash

    def put(self, entry: CacheEntry) -> None:
        return None  # TODO(ADR-001): SET EX + singleflight SET NX

    def invalidate_document(self, ma_tai_lieu: str) -> None:
        return None  # TODO: xóa khóa có nguồn thuộc tài liệu
