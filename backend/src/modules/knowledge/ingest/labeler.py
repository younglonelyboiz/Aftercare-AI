"""Gán knowledge_store / safety_tier theo trang, giống pipeline Docling ban đầu.

Script cũ (scripts/convert_all_with_docling_nlp.py) gán cứng theo số trang cho từng tài liệu, ví dụ BYT 1851:
trang 38-46 -> KHO_1 / CRITICAL_EMERGENCY, còn lại KHO_2 / STANDARD_HOMECARE. Ở đây admin nhập các dải trang đó
lúc tải PDF lên; trang không nhập -> KHO_2 / STANDARD_HOMECARE. Sửa từng đoạn ở màn xem trước nếu cần.
"""
from __future__ import annotations

import re

KHO_1 = "KHO_1_CANH_BAO_CO_DO_CAP_CUU"
KHO_2 = "KHO_2_CHAM_SOC_HOI_PHUC_THEO_DOI"
CRITICAL = "CRITICAL_EMERGENCY"
HIGH_RISK = "HIGH_RISK_WARNING"
STANDARD = "STANDARD_HOMECARE"

STORES = (KHO_1, KHO_2)
TIERS = (CRITICAL, HIGH_RISK, STANDARD)


def parse_pages(spec: str | None) -> set[int]:
    """'38-46, 49' -> {38..46, 49}. Ném ValueError nếu sai cú pháp."""
    pages: set[int] = set()
    for part in (spec or "").replace(";", ",").split(","):
        part = part.strip()
        if not part:
            continue
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)|(\d+)", part)
        if not m:
            raise ValueError(f"Dải trang không hợp lệ: '{part}'. Ví dụ đúng: 38-46, 49")
        a, b = (int(m.group(1)), int(m.group(2))) if m.group(1) else (int(m.group(3)), int(m.group(3)))
        if a < 1 or b < a:
            raise ValueError(f"Dải trang không hợp lệ: '{part}'.")
        pages.update(range(a, b + 1))
    return pages


def label_page(pdf_page: int | None, critical_pages: set[int], warning_pages: set[int]) -> dict:
    if pdf_page in critical_pages:
        return {"knowledge_store": KHO_1, "safety_tier": CRITICAL}
    if pdf_page in warning_pages:
        return {"knowledge_store": KHO_1, "safety_tier": HIGH_RISK}
    return {"knowledge_store": KHO_2, "safety_tier": STANDARD}
