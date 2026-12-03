"""Trích danh sách mã tài liệu từ `source_snapshot` (dùng chung cho L1/L2)."""
from __future__ import annotations

from typing import Any


def document_ids(snapshot: Any) -> list[str]:
    """Chấp nhận nhiều dạng: {"documents": [...]}, {"chunks": {ma_tai_lieu: ...}},
    {"chunks": [{"ma_tai_lieu": ...}]}, hoặc list[{"ma_tai_lieu": ...}]."""
    found: list[str] = []

    def add(v: Any) -> None:
        if v is not None and str(v) not in found:
            found.append(str(v))

    def from_items(items: Any) -> None:
        if isinstance(items, dict):
            for k, v in items.items():
                add(v.get("ma_tai_lieu") if isinstance(v, dict) and v.get("ma_tai_lieu") else k)
        elif isinstance(items, (list, tuple)):
            for it in items:
                if isinstance(it, dict):
                    add(it.get("ma_tai_lieu"))
                else:
                    add(it)

    if isinstance(snapshot, dict):
        from_items(snapshot.get("documents") or [])
        chunks = snapshot.get("chunks")
        if isinstance(chunks, dict):
            for k, v in chunks.items():
                add(v.get("ma_tai_lieu") if isinstance(v, dict) and v.get("ma_tai_lieu") else k)
        else:
            from_items(chunks or [])
    elif isinstance(snapshot, (list, tuple)):
        from_items(snapshot)
    return found
