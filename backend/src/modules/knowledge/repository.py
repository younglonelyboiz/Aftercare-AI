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


# ---- Tài liệu admin tải lên (PDF -> chunk -> vector) ----

def list_documents(s: Session) -> list[KnowledgeDocument]:
    return list(s.scalars(select(KnowledgeDocument).order_by(KnowledgeDocument.khoa_tai_lieu,
                                                             KnowledgeDocument.tao_luc.desc())))


def get_document(s: Session, ma: UUID) -> KnowledgeDocument | None:
    return s.get(KnowledgeDocument, ma)


def versions_of(s: Session, khoa: str) -> list[KnowledgeDocument]:
    return list(s.scalars(select(KnowledgeDocument).where(KnowledgeDocument.khoa_tai_lieu == khoa)))


def chunk_counts(s: Session) -> dict[UUID, int]:
    from sqlalchemy import func
    rows = s.execute(select(KnowledgeChunkLink.ma_tai_lieu, func.count()).group_by(KnowledgeChunkLink.ma_tai_lieu))
    return {ma: n for ma, n in rows}


def insert_chunks(s: Session, ma_tai_lieu: UUID, rows: list[dict]) -> None:
    """Ghi chunk mới (đã có embedding) và liên kết với tài liệu, trong cùng transaction của session."""
    for r in rows:
        s.add(MedicalKnowledgeChunk(**r))
    s.flush()
    for r in rows:
        s.add(KnowledgeChunkLink(ma_tai_lieu=ma_tai_lieu, chunk_id=r["chunk_id"], ma_bam_luc_lien_ket=_sha(r["content"])))
    s.flush()


def document_chunks(s: Session, ma_tai_lieu: UUID) -> list[MedicalKnowledgeChunk]:
    return list(s.scalars(
        select(MedicalKnowledgeChunk)
        .join(KnowledgeChunkLink, KnowledgeChunkLink.chunk_id == MedicalKnowledgeChunk.chunk_id)
        .where(KnowledgeChunkLink.ma_tai_lieu == ma_tai_lieu)
        .order_by(MedicalKnowledgeChunk.pdf_page, MedicalKnowledgeChunk.chunk_id)))


def get_chunk(s: Session, chunk_id: str) -> MedicalKnowledgeChunk | None:
    return s.scalar(select(MedicalKnowledgeChunk).where(MedicalKnowledgeChunk.chunk_id == chunk_id))


def document_of_chunk(s: Session, chunk_id: str) -> KnowledgeDocument | None:
    return s.scalar(select(KnowledgeDocument)
                    .join(KnowledgeChunkLink, KnowledgeChunkLink.ma_tai_lieu == KnowledgeDocument.ma)
                    .where(KnowledgeChunkLink.chunk_id == chunk_id))


def delete_document(s: Session, ma: UUID) -> None:
    """Xoá tài liệu + liên kết + chunk chỉ thuộc riêng tài liệu này (chunk dùng chung với tài liệu khác giữ lại)."""
    from sqlalchemy import delete
    ids = list(s.scalars(select(KnowledgeChunkLink.chunk_id).where(KnowledgeChunkLink.ma_tai_lieu == ma)))
    s.execute(delete(KnowledgeChunkLink).where(KnowledgeChunkLink.ma_tai_lieu == ma))
    if ids:
        shared = set(s.scalars(select(KnowledgeChunkLink.chunk_id).where(KnowledgeChunkLink.chunk_id.in_(ids))))
        own = [i for i in ids if i not in shared]
        if own:
            s.execute(delete(MedicalKnowledgeChunk).where(MedicalKnowledgeChunk.chunk_id.in_(own)))
    s.execute(delete(KnowledgeDocument).where(KnowledgeDocument.ma == ma))


def relink_chunk(s: Session, chunk_id: str, content: str) -> None:
    """Nội dung chunk đổi (admin sửa trong bản nháp): cập nhật mã băm liên kết cho khớp."""
    s.execute(update(KnowledgeChunkLink).where(KnowledgeChunkLink.chunk_id == chunk_id)
              .values(ma_bam_luc_lien_ket=_sha(content)))


def index_problems(s: Session, ma_tai_lieu: UUID) -> list[str]:
    """Kiểm tra trước khi kích hoạt: có chunk, mọi chunk có vector và mã băm liên kết khớp nội dung."""
    rows = s.execute(
        select(MedicalKnowledgeChunk.chunk_id, MedicalKnowledgeChunk.content,
               MedicalKnowledgeChunk.embedding.is_(None), KnowledgeChunkLink.ma_bam_luc_lien_ket)
        .join(KnowledgeChunkLink, KnowledgeChunkLink.chunk_id == MedicalKnowledgeChunk.chunk_id)
        .where(KnowledgeChunkLink.ma_tai_lieu == ma_tai_lieu)).all()
    if not rows:
        return ["tài liệu không có đoạn nào"]
    out = []
    for cid, content, no_vec, h in rows:
        if no_vec:
            out.append(f"{cid} thiếu vector")
        if h != _sha(content):
            out.append(f"{cid} mã băm không khớp nội dung")
    return out
