"""A13 — Knowledge: tìm kiếm tài liệu đã duyệt (BM25 + dense + RRF + rerank).

Mô hình nặng chỉ nạp ở lần gọi `search` đầu tiên (không nạp lúc import).
"""
from __future__ import annotations

import hashlib
import threading
from typing import Optional

from src.core.security import AuthContext
from src.modules.assistant.schemas import Evidence

_retriever = None
_lock = threading.Lock()


def _get_retriever():
    global _retriever
    if _retriever is None:
        with _lock:
            if _retriever is None:
                from src.modules.knowledge.retriever import PgVectorRetriever
                _retriever = PgVectorRetriever()
    return _retriever


def set_retriever(retriever) -> None:
    """Tiêm retriever giả (test)."""
    global _retriever
    _retriever = retriever


def search(query: str, ctx: AuthContext, top_k: int = 5) -> list[Evidence]:
    # TODO(A10): chỉ trả đoạn thuộc phiên bản DA_DUYET (lọc theo approved_chunk_ids()).
    chunks = _get_retriever().retrieve(query, top_k=top_k)
    out: list[Evidence] = []
    for c in chunks:
        text = c["content"]
        out.append(Evidence(kind="tai_lieu", ref_id=str(c["chunk_id"]), text=text,
                            hash=hashlib.sha256(text.encode("utf-8")).hexdigest()))
    return out


def approved_chunk_ids() -> set[str]:
    """TODO(A10): đọc các đoạn thuộc phiên duyệt hiện hành. Bảo thủ: rỗng."""
    return set()


def is_snapshot_valid(snapshot: dict) -> bool:
    """TODO(A10): xác minh `phien_duyet` của cache hit. Bảo thủ: False (coi là MISS)."""
    return False
