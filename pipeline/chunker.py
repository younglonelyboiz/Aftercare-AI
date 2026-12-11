"""Backward-compatible entry point for the unchanged legacy page-aware chunker.

The implementation is shared with the backend PDF upload pipeline.
"""
from backend.src.modules.knowledge.ingest.page_chunker import (
    chunk_page_indexed_records,
    clean_text_in_chunk,
    split_text_into_semantic_blocks,
)

__all__ = ["chunk_page_indexed_records", "clean_text_in_chunk", "split_text_into_semantic_blocks"]
