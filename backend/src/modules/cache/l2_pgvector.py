"""L2 — semantic cache trên pgvector, bảng `query_cache_entries` (ADR-001).

Cấu hình sản xuất = B1 tuned của benchmark: cosine >= 0.82 + Guard v4, KHÔNG NLI, cộng
prefilter và whitelist margin gate. Ngưỡng 0.82 lấy từ
`benchmarks/cache/results/2026-12-01-dev-gpu-v5-whitelist-guard/dev/lock.json` (selected.B1.cosine);
thứ tự quyết định theo `benchmarks/cache/engine.py::Engine.decide`:
prefilter -> embed -> whitelist margin -> top-3 cosine -> (cosine >= ngưỡng) -> Guard.

Lưu ý: cột `cau_hoi_chuan_hoa` giữ câu gốc (đã gộp khoảng trắng, còn dấu) vì Guard v4 và embedding
bge-m3 của benchmark chạy trên câu gốc. Trích dẫn nằm trong `source_snapshot["citations"]`.
Mọi lỗi hạ tầng -> None / bỏ qua, không raise.
"""
from __future__ import annotations

import logging
from collections import OrderedDict
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Sequence

from sqlalchemy import func, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from src.modules.cache.guard import Guard, WhitelistGate, load_rules, prefilter, unit
from src.modules.cache.models import QueryCacheEntry
from src.modules.cache.refs import document_ids
from src.modules.cache.schemas import CacheCandidate, CacheEntry, NormalizedQuery

log = logging.getLogger(__name__)

# benchmarks/cache/.../dev/lock.json -> selected.B1.cosine
LOCKED_COSINE_B1 = 0.82
TOP_K = 3


def _default_embed(text_: str) -> list[float]:
    from src.modules.knowledge.service import embed

    return embed(text_)


def _default_token_count(text_: str) -> int:
    # Xấp xỉ không cần tokenizer; benchmark dùng tokenizer bge-m3 (truyền `token_count` để khớp).
    return len(text_.split())


class PgSemanticCache:
    def __init__(
        self,
        session_factory: Callable[[], Any] | None = None,
        embed: Callable[[str], Sequence[float]] | None = None,
        threshold: float = LOCKED_COSINE_B1,
        ttl_seconds: int = 7 * 24 * 3600,
        token_count: Callable[[str], int] | None = None,
        rules: dict | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._embed = embed or _default_embed
        self._threshold = threshold
        self._ttl = ttl_seconds
        self._token_count = token_count or _default_token_count
        rules = rules or load_rules()
        self._wl_cfg = rules["whitelist"]
        self._guard = Guard(rules["guard"])
        self._gate = WhitelistGate(self._embed, self._wl_cfg)
        self._memo: "OrderedDict[str, tuple[float, ...]]" = OrderedDict()

    # ------------------------------------------------------------------ helpers
    def _sessions(self):
        if self._session_factory is not None:
            return self._session_factory()
        from src.core.db import get_session_factory

        return get_session_factory()()

    @staticmethod
    def _raw(q: NormalizedQuery) -> str:
        return q.raw_text or q.text

    def embedding_of(self, q: NormalizedQuery) -> tuple[float, ...] | None:
        """Vector đã tính ở lần `get` gần nhất cho câu này (để A13 tái dùng khi MISS)."""
        return q.embedding or self._memo.get(q.query_hash)

    def _remember(self, q: NormalizedQuery, vec: Sequence[float]) -> None:
        self._memo[q.query_hash] = tuple(vec)
        self._memo.move_to_end(q.query_hash)
        while len(self._memo) > 256:
            self._memo.popitem(last=False)

    def _admit(self, raw: str):
        """prefilter + embed + whitelist margin. Trả vector đơn vị hoặc None nếu bị chặn."""
        if prefilter(raw, self._wl_cfg, self._token_count(raw)):
            return None
        vec = unit(self._embed(raw))
        return vec if self._gate.passes(vec) else None

    # --------------------------------------------------------------------- API
    def get(self, q: NormalizedQuery) -> CacheCandidate | None:
        try:
            raw = self._raw(q)
            vec = self._admit(raw)
            if vec is None:
                return None
            self._remember(q, vec)
            dist = QueryCacheEntry.embedding.cosine_distance(vec)
            stmt = (
                select(QueryCacheEntry, (1 - dist).label("score"))
                .where(
                    QueryCacheEntry.intent == q.intent,
                    QueryCacheEntry.versions == dict(q.versions),
                    QueryCacheEntry.het_han_luc > func.now(),
                    QueryCacheEntry.vo_hieu_luc.is_(None),
                )
                .order_by(dist, QueryCacheEntry.ma)
                .limit(TOP_K)
            )
            with self._sessions() as s:
                rows = s.execute(stmt).all()
                for row, score in rows:
                    score = float(score)
                    if score < self._threshold:
                        continue
                    ok, reasons = self._guard.compare(raw, row.cau_hoi_chuan_hoa)
                    if not ok:
                        # Không log câu người dùng (dữ liệu sức khỏe); chỉ log entry + trường lệch.
                        log.info("cache L2: guard chặn entry=%s score=%.3f lệch=%s", row.ma, score, reasons)
                        continue
                    row.so_lan_hit = (row.so_lan_hit or 0) + 1
                    snap = row.source_snapshot
                    snap = dict(snap) if isinstance(snap, dict) else {"chunks": snap}
                    cand = CacheCandidate(
                        entry_id=str(row.ma),
                        layer="L2",
                        response=row.cau_tra_loi,
                        citations=tuple(snap.get("citations") or ()),
                        source_snapshot=snap,
                        score=score,
                    )
                    s.commit()
                    return cand
            return None
        except Exception as exc:
            log.warning("cache L2 get lỗi, coi như MISS: %s", exc)
            return None

    def put(self, entry: CacheEntry) -> None:
        try:
            q = entry.query
            raw = self._raw(q)
            vec = q.embedding
            if vec is None:
                vec = self._admit(raw)  # không ghi câu ngoài whitelist / có dấu hiệu cá nhân
                if vec is None:
                    return None
            else:
                if prefilter(raw, self._wl_cfg, self._token_count(raw)) or not self._gate.passes(unit(vec)):
                    return None
                vec = unit(vec)
            snap = dict(entry.source_snapshot)
            snap["citations"] = list(entry.citations)
            snap.setdefault("documents", document_ids(entry.source_snapshot))
            expires = datetime.now(timezone.utc) + timedelta(seconds=self._ttl)
            values = dict(
                khoa_exact=q.query_hash,
                cau_hoi_chuan_hoa=raw,
                embedding=vec,
                intent=q.intent,
                ngon_ngu=str(q.versions.get("lang", "vi")),
                cau_tra_loi=entry.response,
                source_snapshot=snap,
                versions=dict(q.versions),
                het_han_luc=expires,
            )
            stmt = pg_insert(QueryCacheEntry).values(**values)
            stmt = stmt.on_conflict_do_update(
                index_elements=[QueryCacheEntry.khoa_exact],
                set_={k: stmt.excluded[k] for k in values if k != "khoa_exact"} | {"vo_hieu_luc": None},
            )
            with self._sessions() as s:
                s.execute(stmt)
                s.commit()
        except Exception as exc:
            log.warning("cache L2 put lỗi: %s", exc)

    def invalidate_document(self, ma_tai_lieu: str) -> None:
        """Đặt `vo_hieu_luc = now()` cho entry có source_snapshot tham chiếu tài liệu."""
        try:
            doc = str(ma_tai_lieu)
            snap = QueryCacheEntry.source_snapshot
            cond = or_(
                snap.contains({"documents": [doc]}),
                snap.contains([{"ma_tai_lieu": doc}]),
                snap.contains({"chunks": [{"ma_tai_lieu": doc}]}),
                # chunks dạng dict khóa theo ma_tai_lieu; chỉ đúng khi 'chunks' là object
                text("(jsonb_typeof(query_cache_entries.source_snapshot -> 'chunks') = 'object' "
                     "AND jsonb_exists(query_cache_entries.source_snapshot -> 'chunks', :doc))").bindparams(doc=doc),
            )
            with self._sessions() as s:
                s.execute(
                    update(QueryCacheEntry)
                    .where(cond, QueryCacheEntry.vo_hieu_luc.is_(None))
                    .values(vo_hieu_luc=func.now())
                )
                s.commit()
        except Exception as exc:
            log.warning("cache L2 invalidate lỗi: %s", exc)
