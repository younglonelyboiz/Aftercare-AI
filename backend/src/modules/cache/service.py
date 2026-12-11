"""A16 — Query Cache hai tầng (ADR-001). Public API của module `cache`.

Hiện là khung: khi `enabled=False` (mặc định, chờ đạt gate) mọi lookup là MISS
và write bị bỏ qua. Thứ tự tra khi bật: L1 exact → L2 semantic.
Mọi hit phải qua `snapshot_validator` (A10 `phien_duyet`) và `output_check` (A15);
không xác minh được thì coi là MISS.
"""
from __future__ import annotations

import hashlib
import re
import unicodedata
from typing import Callable, Protocol, Sequence

from src.modules.cache.schemas import CacheCandidate, CacheEntry, CacheHit, NormalizedQuery


class CacheLayer(Protocol):
    def get(self, q: NormalizedQuery) -> CacheCandidate | None:
        """Lỗi hạ tầng → trả None (MISS), không raise ra orchestrator."""
        ...

    def put(self, entry: CacheEntry) -> None: ...

    def invalidate_document(self, ma_tai_lieu: str) -> None: ...


def normalize(text: str, intent: str, versions: dict[str, str] | None = None) -> NormalizedQuery:
    s = unicodedata.normalize("NFD", text.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d")
    s = re.sub(r"[^\w\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    v = versions or {}
    key = s + "|" + intent + "|" + "|".join(f"{k}={v[k]}" for k in sorted(v))
    return NormalizedQuery(text=s, query_hash=hashlib.sha256(key.encode()).hexdigest(), intent=intent, versions=v,
                           raw_text=" ".join(text.split()))


class QueryCache:
    def __init__(
        self,
        layers: Sequence[CacheLayer] = (),
        *,
        enabled: bool = False,
        snapshot_validator: Callable[[dict], bool] = lambda _s: False,
        output_check: Callable[[CacheCandidate], bool] = lambda _c: False,
    ) -> None:
        self._layers = list(layers)
        self._enabled = enabled
        self._snapshot_ok = snapshot_validator
        self._output_ok = output_check

    @property
    def enabled(self) -> bool:
        return self._enabled

    def lookup(self, q: NormalizedQuery, *, first: int = 0, last: int | None = None) -> CacheHit | None:
        """Tra lần lượt các tầng [first, last). L1 = tầng 0 (khớp chính xác), L2 = tầng 1 (ngữ nghĩa)."""
        if not self._enabled:
            return None
        for i, layer in enumerate(self._layers):
            if i < first or (last is not None and i >= last):
                continue
            try:
                cand = layer.get(q)
            except Exception:  # lỗi hạ tầng → MISS
                cand = None
            if cand is None:
                continue
            if self._snapshot_ok(cand.source_snapshot) and self._output_ok(cand):
                self._promote(q, cand, self._layers[:i])  # ADR-001: alias hash(Q_new) → L1
                return CacheHit(cand)
            return None  # có ứng viên nhưng không xác minh được → MISS, không thử tầng sau
        return None

    @staticmethod
    def _promote(q: NormalizedQuery, cand: CacheCandidate, upper: Sequence[CacheLayer]) -> None:
        entry = CacheEntry(query=q, response=cand.response, citations=cand.citations,
                           source_snapshot=cand.source_snapshot)
        for layer in upper:
            try:
                try:
                    layer.put(entry, entry_id=cand.entry_id)
                except TypeError:
                    layer.put(entry)
            except Exception:
                pass

    def write(self, entry: CacheEntry) -> None:
        if not self._enabled:
            return
        for layer in self._layers:
            try:
                layer.put(entry)
            except Exception:
                pass  # TODO: log; write-back lỗi không ảnh hưởng lượt chat

    def invalidate_document(self, ma_tai_lieu: str) -> None:
        for layer in self._layers:
            try:
                layer.invalidate_document(ma_tai_lieu)
            except Exception:
                pass


def purge_expired(session) -> int:
    """W04: xóa query_cache_entries đã hết hạn (`het_han_luc < now()`). Trả số dòng đã xóa.

    TODO(ADR-001): dọn thêm entry khác `versions` hiện tại và plan template cũ (ADR-002).
    """
    from sqlalchemy import delete, func

    from src.modules.cache.models import QueryCacheEntry

    result = session.execute(delete(QueryCacheEntry).where(QueryCacheEntry.het_han_luc < func.now()))
    return int(result.rowcount or 0)
