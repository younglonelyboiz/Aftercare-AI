"""PDF -> danh sách đoạn (chunk) bằng Docling, giữ trang nguồn.

Sửa các lỗi của script Docling cũ:
1. Cấp heading: bật heading_hierarchy_options (bookmark, đánh số, cỡ chữ) thay vì lấy độ sâu cây.
2. Header/footer trang: HybridChunker chỉ đi qua phần body, page_header/page_footer nằm ở furniture nên bị bỏ.
3. Cắt theo cấu trúc tài liệu (mục / đoạn / bảng) bằng HybridChunker, không cắt cứng theo trang;
   đoạn vắt qua trang vẫn giữ nguyên, trang nguồn lấy từ provenance.
4. Bảng xuất Markdown qua serializer (cần doc), lặp lại dòng tiêu đề bảng khi bảng bị chia.
OCR tắt: PDF phác đồ có lớp chữ; OCR mặc định (tiếng Anh) làm hỏng dấu tiếng Việt. PDF scan sẽ ra rỗng và báo lỗi.
"""
from __future__ import annotations
from src.core.config import env_value

from dataclasses import dataclass, field
import re
import os
from pathlib import Path

from src.modules.knowledge.ingest.cleaner import clean_vietnamese_text

EMBED_MODEL = "BAAI/bge-m3"
MAX_TOKENS = 400          # ~1200 ký tự tiếng Việt, cùng cỡ chunk của pipeline cũ (max_chunk_chars=1200)
MIN_CHARS = 50
_TOC = re.compile(r"\.{6,}\s*\|?\s*\d+")    # dòng mục lục "4.5. Xử trí ......... | 52"


@dataclass
class RawChunk:
    content: str
    section_title: str
    pdf_page: int | None
    has_table: bool
    headings: list[str] = field(default_factory=list)
    source_meta: dict = field(default_factory=dict)


class EmptyDocument(ValueError):
    pass


_converter = None
_chunker = None


def _get_converter():
    global _converter
    if _converter is None:
        from docling.datamodel.base_models import InputFormat
        from docling.datamodel.pipeline_options import HeadingHierarchyOptions, PdfPipelineOptions
        from docling.document_converter import DocumentConverter, PdfFormatOption

        opts = PdfPipelineOptions(do_ocr=False, do_table_structure=True,
                                  heading_hierarchy_options=HeadingHierarchyOptions(enabled=True))
        _converter = DocumentConverter(format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=opts)})
    return _converter


def _get_chunker():
    global _chunker
    if _chunker is None:
        from docling_core.transforms.chunker.hierarchical_chunker import (
            ChunkingDocSerializer, ChunkingSerializerProvider,
        )
        from docling_core.transforms.chunker.hybrid_chunker import HybridChunker
        from docling_core.transforms.chunker.tokenizer.huggingface import HuggingFaceTokenizer
        from docling_core.transforms.serializer.markdown import MarkdownTableSerializer
        from transformers import AutoTokenizer

        class _MarkdownTables(ChunkingSerializerProvider):
            def get_serializer(self, doc):
                return ChunkingDocSerializer(doc=doc, table_serializer=MarkdownTableSerializer())

        tok = HuggingFaceTokenizer(tokenizer=AutoTokenizer.from_pretrained(EMBED_MODEL), max_tokens=MAX_TOKENS)
        _chunker = HybridChunker(tokenizer=tok, merge_peers=True, repeat_table_header=True,
                                 serializer_provider=_MarkdownTables())
    return _chunker


def _first_page(chunk) -> int | None:
    pages = [p.page_no for it in chunk.meta.doc_items for p in (getattr(it, "prov", None) or [])]
    return min(pages) if pages else None


def _extract_docling_chunks(pdf_path: str | Path) -> list[RawChunk]:
    """Bóc PDF thành các đoạn đã làm sạch. Ném EmptyDocument nếu không có chữ (PDF scan)."""
    doc = _get_converter().convert(str(pdf_path)).document
    chunker = _get_chunker()
    out: list[RawChunk] = []
    for ch in chunker.chunk(dl_doc=doc):
        text = clean_vietnamese_text(ch.text)
        if len(text) < MIN_CHARS or len(_TOC.findall(text)) >= 3:
            continue
        headings = [clean_vietnamese_text(h) for h in (ch.meta.headings or [])]
        has_table = any(getattr(it, "label", None) and it.label.value == "table" for it in ch.meta.doc_items)
        out.append(RawChunk(content=text, section_title=headings[-1] if headings else "",
                            pdf_page=_first_page(ch), has_table=has_table, headings=headings))
    if not out:
        raise EmptyDocument("Không bóc được chữ nào từ PDF (có thể là PDF scan, chưa hỗ trợ OCR tiếng Việt).")
    return out


def extract_chunks(pdf_path: str | Path) -> list[RawChunk]:
    """Chọn bộ đọc PDF. Mặc định verified_docling: Docling đọc từng trang (đối chiếu lớp chữ gốc)
    rồi chia bằng bộ chia theo trang của corpus 192 (page_chunker). Trên BYT+GINA cách này đạt
    Hit@5 84% (ngang corpus 192) so với 78% của Docling HybridChunker; xem
    docs/BAO_CAO_PDF_IR_20261210.md. Đặt KNOWLEDGE_PDF_EXTRACTOR=docling để dùng HybridChunker."""
    backend=env_value('KNOWLEDGE_PDF_EXTRACTOR','verified_docling')
    if backend=='docling':
        return _extract_docling_chunks(pdf_path)
    if backend not in ('quality_native','verified_docling'):
        raise ValueError('KNOWLEDGE_PDF_EXTRACTOR must be docling, quality_native or verified_docling')
    from .quality_pdf import extract_pages,chunk_pages
    if backend=='verified_docling':
        from .verified_docling import extract_verified
        chunks,manifest,_=extract_verified(pdf_path,ocr=env_value('KNOWLEDGE_PDF_OCR','auto'))
    else:
        pages,manifest=extract_pages(pdf_path,ocr=env_value('KNOWLEDGE_PDF_OCR','auto'))
        chunks=chunk_pages(pages)
    return [RawChunk(c['content'],c['section_title'],c['pdf_page'],c['has_table'],[],
                     {'source_sha256':manifest['source_sha256'],'pdf_pages':c['pdf_pages'],
                      'extractor':c['extraction_method'],'quality_warnings':c['quality_warnings'],
                      'ocr_corrections':c['ocr_corrections']})
            for c in chunks]
