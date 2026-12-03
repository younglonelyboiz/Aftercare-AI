"""L1 — exact match trên Redis (ADR-001 §3, §4.7).

Khóa `qc:v1:{query_hash}` → JSON {entry_id, response, citations, source_snapshot}, TTL từ ctor.
Tập `qc:doc:{ma_tai_lieu}` liệt kê các khóa phụ thuộc tài liệu để vô hiệu hóa đồng bộ.
Redis không có (client None) hoặc lỗi → MISS / bỏ qua, không bao giờ raise (fail-open cho tối ưu).
"""
from __future__ import annotations

import json
import logging
from typing import Any

from src.modules.cache.refs import document_ids
from src.modules.cache.schemas import CacheCandidate, CacheEntry, NormalizedQuery

log = logging.getLogger(__name__)

KEY_PREFIX = "qc:v1:"
DOC_PREFIX = "qc:doc:"


def _client(explicit: Any) -> Any | None:
    if explicit is not None:
        return explicit
    try:
        from src.core.redis import get_redis

        return get_redis()
    except Exception:  # pragma: no cover - cấu hình lỗi
        return None


class RedisExactCache:
    def __init__(self, redis_client=None, ttl_seconds: int = 3600) -> None:
        self._redis = redis_client
        self._ttl = ttl_seconds

    def get(self, q: NormalizedQuery) -> CacheCandidate | None:
        r = _client(self._redis)
        if r is None:
            return None
        try:
            raw = r.get(KEY_PREFIX + q.query_hash)
            if not raw:
                return None
            data = json.loads(raw)
            return CacheCandidate(
                entry_id=str(data["entry_id"]),
                layer="L1",
                response=data["response"],
                citations=tuple(data.get("citations") or ()),
                source_snapshot=data.get("source_snapshot") or {},
                score=1.0,
            )
        except Exception as exc:
            log.warning("cache L1 get lỗi, coi như MISS: %s", exc)
            return None

    def put(self, entry: CacheEntry, entry_id: str | None = None) -> None:
        """Ghi entry. `entry_id` (id dòng L2) dùng cho alias promotion; mặc định = query_hash."""
        r = _client(self._redis)
        if r is None:
            return None
        key = KEY_PREFIX + entry.query.query_hash
        try:
            payload = json.dumps(
                {
                    "entry_id": entry_id or entry.query.query_hash,
                    "response": entry.response,
                    "citations": list(entry.citations),
                    "source_snapshot": entry.source_snapshot,
                },
                ensure_ascii=False,
                default=str,
            )
            r.set(key, payload, ex=self._ttl)
            for doc in document_ids(entry.source_snapshot):
                dkey = DOC_PREFIX + doc
                r.sadd(dkey, key)
                r.expire(dkey, self._ttl * 2)
        except Exception as exc:
            log.warning("cache L1 put lỗi: %s", exc)
        # TODO(ADR-001 §4.7): singleflight SET NX EX theo query_hash (fail-open).

    def invalidate_document(self, ma_tai_lieu: str) -> None:
        r = _client(self._redis)
        if r is None:
            return None
        dkey = DOC_PREFIX + ma_tai_lieu
        try:
            keys = list(r.smembers(dkey) or ())
            if keys:
                r.delete(*keys)
            r.delete(dkey)
        except Exception as exc:
            log.warning("cache L1 invalidate lỗi: %s", exc)
