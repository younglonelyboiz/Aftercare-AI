"""Chạy luồng upload hiện tại (Docling HybridChunker, extract.py) trên 2 PDF gốc -> docling_chunks.json.
Chạy từ thư mục backend:  python ../Data/chunking_eval/build_docling_chunks.py
"""
import json, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from src.modules.knowledge.ingest.extract import extract_chunks  # noqa: E402

PDFS = {
    "BYT_1851": next((ROOT / "Data/raw").glob("*.pdf")),
    "GINA_2023": next((ROOT / "Data").glob("GINA-2023*.pdf")),
}

out = []
for tag, pdf in PDFS.items():
    t = time.perf_counter()
    for i, c in enumerate(extract_chunks(pdf), 1):
        out.append({"chunk_id": f"DOC-{tag}-{i:03d}", "doc": tag, "pdf_page": c.pdf_page,
                    "has_table": c.has_table, "section_title": c.section_title, "content": c.content})
    print(tag, "xong", round(time.perf_counter() - t, 1), "s")
Path(__file__).with_name("docling_chunks.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
print(len(out), "chunks")
