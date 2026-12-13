"""
RAG Sub-package for Aftercare-AI.
Phân đoạn theo trang, nhúng vector bge-m3 và nạp tri thức y khoa vào pgvector.
"""

from .chunker import chunk_page_indexed_records
from .embedder_bge_m3 import BGEM3Embedder
from .ingest_to_pgvector import ingest_chunks_to_pgvector

__all__ = [
    "chunk_page_indexed_records",
    "BGEM3Embedder",
    "ingest_chunks_to_pgvector",
]
