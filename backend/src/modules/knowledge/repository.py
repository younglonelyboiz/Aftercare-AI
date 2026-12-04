"""Truy vấn A10 Knowledge Registry: knowledge_documents, knowledge_chunk_links; chỉ ĐỌC medical_knowledge_chunks."""
from __future__ import annotations

import hashlib
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.modules.knowledge.models import KnowledgeChunkLink, KnowledgeDocument, MedicalKnowledgeChunk


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approved_chunk_ids(s: Session) -> set[str]:
    rows = s.execute(
        select(KnowledgeChunkLink.chunk_id, KnowledgeChunkLink.ma_bam_luc_lien_ket, MedicalKnowledgeChunk.content)
        .join(KnowledgeDocument, KnowledgeDocument.ma == KnowledgeChunkLink.ma_tai_lieu)
        .join(MedicalKnowledgeChunk, MedicalKnowledgeChunk.chunk_id == KnowledgeChunkLink.chunk_id)
        .where(KnowledgeDocument.trang_thai == "DA_DUYET"))
    return {cid for cid, h, content in rows if h == _sha(content)}


def chunk_hashes(s: Session, chunk_ids: list[str]) -> dict[str, str]:
    rows = s.execute(select(MedicalKnowledgeChunk.chunk_id, MedicalKnowledgeChunk.content)
                     .where(MedicalKnowledgeChunk.chunk_id.in_(chunk_ids)))
    return {cid: _sha(content) for cid, content in rows}


def chunks_by_document_name(s: Session) -> dict[str, list[tuple[str, str]]]:
    out: dict[str, list[tuple[str, str]]] = {}
    for cid, name, content in s.execute(select(MedicalKnowledgeChunk.chunk_id, MedicalKnowledgeChunk.document_name,
                                               MedicalKnowledgeChunk.content)):
        out.setdefault(name or "khong_ro_tai_lieu", []).append((cid, content))
    return out


def get_document_by_key(s: Session, khoa: str, phien_ban: str) -> KnowledgeDocument | None:
    return s.scalar(select(KnowledgeDocument).where(KnowledgeDocument.khoa_tai_lieu == khoa,
                                                    KnowledgeDocument.nhan_phien_ban == phien_ban))


def add_document(s: Session, **kw) -> KnowledgeDocument:
    d = KnowledgeDocument(**kw)
    s.add(d)
    s.flush()
    return d


def link_chunk(s: Session, ma_tai_lieu: UUID, chunk_id: str, content: str) -> None:
    exists = s.scalar(select(KnowledgeChunkLink.ma).where(KnowledgeChunkLink.ma_tai_lieu == ma_tai_lieu,
                                                         KnowledgeChunkLink.chunk_id == chunk_id))
    if exists is None:
        s.add(KnowledgeChunkLink(ma_tai_lieu=ma_tai_lieu, chunk_id=chunk_id, ma_bam_luc_lien_ket=_sha(content)))


def set_status(s: Session, ma: UUID, trang_thai: str) -> KnowledgeDocument | None:
    d = s.get(KnowledgeDocument, ma)
    if d is None:
        return None
    d.trang_thai = trang_thai
    d.phien_duyet = d.phien_duyet + 1  # đổi phiên → cache có snapshot cũ tự hết hợp lệ
    return d
