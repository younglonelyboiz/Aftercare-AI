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
    """Hybrid search (retriever giữ nguyên) rồi chỉ giữ đoạn đã duyệt (A10).

    Lấy dư 3x ứng viên để sau khi lọc vẫn còn đủ top_k.
    """
    chunks = _get_retriever().retrieve(query, top_k=top_k * 3)
    approved = approved_chunk_ids()
    out: list[Evidence] = []
    for c in chunks:
        cid = str(c["chunk_id"])
        if cid not in approved:
            continue
        text = c["content"]
        out.append(Evidence(kind="tai_lieu", ref_id=cid, text=text, hash=content_hash(text)))
        if len(out) >= top_k:
            break
    return out


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approved_chunk_ids(session=None) -> set[str]:
    """A10: chunk thuộc tài liệu DA_DUYET và mã băm lúc liên kết vẫn khớp nội dung hiện tại."""
    from src.modules.knowledge import repository

    with _scope(session) as s:
        return repository.approved_chunk_ids(s)


def is_snapshot_valid(snapshot: dict, session=None) -> bool:
    """A10 cho cache hit: mọi chunk trong snapshot vẫn được duyệt và nội dung không đổi (so hash).

    snapshot = {"chunks": {chunk_id: sha256(content)}, ...}. Snapshot rỗng/sai dạng → False.
    """
    from src.modules.knowledge import repository

    chunks = (snapshot or {}).get("chunks")
    if not isinstance(chunks, dict) or not chunks:
        return False
    try:
        with _scope(session) as s:
            approved = repository.approved_chunk_ids(s)
            current = repository.chunk_hashes(s, list(chunks))
    except Exception:
        return False  # không xác minh được → MISS
    return all(cid in approved and current.get(cid) == h for cid, h in chunks.items())


def _scope(session):
    from contextlib import nullcontext

    if session is not None:
        return nullcontext(session)
    from src.core.db import get_session_factory
    return get_session_factory()()


def embed(text: str) -> list[float]:
    """Embedding bge-m3 (1024 chiều) dùng chung cho cache L2 và plan cache gần đúng. Nạp model lười."""
    from src.modules.knowledge.embedder import BGEM3Embedder

    return list(BGEM3Embedder().embed_text(text))


def register_existing_chunks(session, nguoi_duyet=None, phien_ban: str = "ingest-v1") -> dict:
    """Đăng ký các chunk đã ingest thành tài liệu DA_DUYET (mỗi document_name một tài liệu). Idempotent.

    Chỉ ghi knowledge_documents / knowledge_chunk_links; không đụng medical_knowledge_chunks.
    """
    from datetime import datetime, timezone

    from src.modules.knowledge import repository

    stats = {"documents": 0, "chunks": 0}
    for name, items in repository.chunks_by_document_name(session).items():
        doc = repository.get_document_by_key(session, name, phien_ban)
        if doc is None:
            doc = repository.add_document(
                session, khoa_tai_lieu=name, nhan_phien_ban=phien_ban, trang_thai="DA_DUYET", phien_duyet=1,
                nguoi_duyet=nguoi_duyet, duyet_luc=datetime.now(timezone.utc),
                ma_bam_noi_dung=content_hash("".join(c for _, c in sorted(items))))
        for cid, content in items:
            repository.link_chunk(session, doc.ma, cid, content)
        stats["documents"] += 1
        stats["chunks"] += len(items)
    return stats


def revoke_document(session, ma_tai_lieu) -> bool:
    """Thu hồi tài liệu: chunk của nó không còn được phục vụ, cache có snapshot chứa nó thành MISS."""
    from src.modules.knowledge import repository

    return repository.set_status(session, ma_tai_lieu, "THU_HOI") is not None


def evidence_for(chunk_ids: list[str], session=None) -> list[Evidence]:
    """Nạp nội dung hiện hành của các chunk (để Output Guard kiểm lại cache hit trên nguồn hiện tại)."""
    from sqlalchemy import select

    from src.modules.knowledge.models import MedicalKnowledgeChunk

    with _scope(session) as s:
        rows = s.execute(select(MedicalKnowledgeChunk.chunk_id, MedicalKnowledgeChunk.content)
                         .where(MedicalKnowledgeChunk.chunk_id.in_(chunk_ids)))
        return [Evidence(kind="tai_lieu", ref_id=cid, text=t, hash=content_hash(t)) for cid, t in rows]
