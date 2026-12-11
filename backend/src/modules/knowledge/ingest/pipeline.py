"""PDF -> các dòng medical_knowledge_chunks (đã có embedding). Không chạm DB."""
from __future__ import annotations

import re
import unicodedata
import math
from pathlib import Path
from typing import Callable
from uuid import UUID

from src.modules.knowledge.ingest.extract import RawChunk, extract_chunks
from src.modules.knowledge.ingest.labeler import label_page


def slug(text: str, max_len: int = 50) -> str:
    t = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", t.lower()).strip("_")[:max_len] or "tai_lieu"


def build_rows(raw: list[RawChunk], ma_tai_lieu: UUID, khoa: str, ten_tai_lieu: str, nhan_phien_ban: str,
               embed_batch: Callable[[list[str]], list[list[float]]],
               critical_pages: set[int] = frozenset(), warning_pages: set[int] = frozenset()) -> list[dict]:
    """Gán nhãn theo trang + embedding, trả dict khớp cột MedicalKnowledgeChunk.

    chunk_id = CHK-<8 ký tự đầu mã tài liệu>-P<trang>-<số thứ tự>: duy nhất giữa các phiên bản của cùng tài liệu.
    """
    vectors = embed_batch([c.content for c in raw])
    if len(vectors)!=len(raw):
        raise ValueError('Embedding result count does not match chunks; refusing partial ingestion.')
    if any(len(v)!=1024 or not all(math.isfinite(float(x)) for x in v) for v in vectors):
        raise ValueError('Embedding vectors must contain 1024 finite values.')
    prefix = f"CHK-{ma_tai_lieu.hex[:8].upper()}"
    tag = slug(khoa)
    rows = []
    for i, (c, vec) in enumerate(zip(raw, vectors), start=1):
        page = c.pdf_page or 0
        lab = label_page(page, critical_pages, warning_pages)
        citation = f"{ten_tai_lieu}, PDF Trang {page}" if page else ten_tai_lieu
        meta = {
            "page_index": page - 1 if page else None, "pdf_page": page or None, "printed_page": None,
            "document_tag": tag, "document_name": ten_tai_lieu, "knowledge_store": lab["knowledge_store"],
            "safety_tier": lab["safety_tier"], "section_title": c.section_title, "headings": c.headings,
            "has_table": c.has_table, "char_count": len(c.content), "citation": citation,
            "phien_ban": nhan_phien_ban, "nhan_sua_tay": False,
        }
        for key in ('source_sha256','pdf_pages','extractor','quality_warnings','ocr_corrections'):
            if key in c.source_meta:
                meta[key]=c.source_meta[key]
        rows.append({
            "chunk_id": f"{prefix}-P{page:03d}-{i:03d}", "content": c.content, "embedding": vec,
            "document_name": ten_tai_lieu, "knowledge_store": lab["knowledge_store"],
            "safety_tier": lab["safety_tier"], "section_title": c.section_title, "citation": citation,
            "page_index": meta["page_index"], "pdf_page": meta["pdf_page"], "printed_page": None,
            "document_tag": tag, "has_table": c.has_table, "char_count": len(c.content),
            "meta": meta,
        })
    return rows


def pdf_to_rows(pdf_path: str | Path, ma_tai_lieu: UUID, khoa: str, ten_tai_lieu: str, nhan_phien_ban: str,
                embed_batch: Callable[[list[str]], list[list[float]]],
                critical_pages: set[int] = frozenset(), warning_pages: set[int] = frozenset()) -> list[dict]:
    return build_rows(extract_chunks(pdf_path), ma_tai_lieu, khoa, ten_tai_lieu, nhan_phien_ban, embed_batch,
                      critical_pages, warning_pages)
