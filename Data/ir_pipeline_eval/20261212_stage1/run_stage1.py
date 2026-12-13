"""Giai đoạn 1 (nhập tài liệu): quét cách chia chunk và cách gán kho trên đường upload hiện tại.

Bước build (Docling, chạy một lần, tiến trình riêng):
    D:/venv-gpu/Scripts/python.exe run_stage1.py build
Bước eval (harness, dùng lại page records đã lưu):
    D:/venv-gpu/Scripts/python.exe run_stage1.py

Biến thể:
  size{800,1200,1600,2000}    max_chunk_chars của page_chunker (1200 = mặc định, giống corpus 192)
  repair                      bật sửa lỗi chữ kiểu corpus 192 (repair_legacy_text)
  dual                        trang chuyên gia đánh dấu "KHO 1 & KHO 2" -> nhãn ALL (thấy từ cả hai kho)
Chấm chính theo trang (page), kèm cover/contain. So với corpus 192 cùng cấu hình.
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(ROOT / "backend"))

PDFS = {
    "byt_1851": ("Bộ Y tế - Quyết định 1851/QĐ-BYT", lambda: next((ROOT / "Data/raw").glob("H*ng-d*n*.pdf")),
                 {38, 39, 41, 42, 43, 44, 45, 46}, set()),
    "gina_2023": ("GINA 2023 (Bản dịch Tiếng Việt)", lambda: ROOT / "Data/GINA-2023-Ban-Dich-Tieng-Viet-Hen-Phe-Quan.pdf",
                  {40, 41, 42, 43}, {19, 20, 49}),
}
# docs/BaoCao_PhanTach_KhoTriThuc_Va_TrangTaiLieu.md: các trang ghi "KHO 1 & KHO 2"
EXPERT_DUAL = {"byt_1851": {40, 41}, "gina_2023": {19, 20, 40, 41, 49}}
RECORDS = HERE / "page_records.json"


def build():
    from src.modules.knowledge.ingest.verified_docling import extract_verified
    out = {}
    for tag, (_, pdf, _, _) in PDFS.items():
        t = time.time()
        chunks, manifest, records = extract_verified(pdf(), ocr="auto")
        audit = {c["pdf_page"]: c["quality_warnings"] for c in chunks}
        out[tag] = {"seconds": round(time.time() - t, 1), "records": [
            {k: r[k] for k in ("formatted_markdown", "pdf_page", "page_index", "headings", "has_tables")}
            | {"quality_warnings": audit.get(r["pdf_page"], [])} for r in records]}
        print(tag, len(records), "pages", out[tag]["seconds"], "s", flush=True)
    RECORDS.write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")


def make_corpus(saved, size=1200, repair=False, dual=False):
    from src.modules.knowledge.ingest.labeler import label_page
    from src.modules.knowledge.ingest.page_chunker import chunk_page_indexed_records
    out = []
    for tag, (name, _, crit, warn) in PDFS.items():
        recs = [dict(r, document_tag=tag, document=name) for r in saved[tag]["records"]]
        for i, c in enumerate(chunk_page_indexed_records(recs, max_chunk_chars=size, min_chunk_chars=1,
                                                         repair_legacy_text=repair), 1):
            m = c["metadata"]
            page = int(m["pdf_page"])
            lab = label_page(page, crit, warn)
            if dual and page in EXPERT_DUAL[tag]:
                lab = {**lab, "knowledge_store": "ALL"}
            out.append({"chunk_id": f"S1-{tag.upper()}-P{page:02d}-{i:03d}", "content": c["content"],
                        "section_title": m["section_title"] or "", "document_name": name, "document_tag": tag,
                        "pdf_page": page, "pdf_pages": [page], "has_table": m["has_table"],
                        "citation": m["citation"], **lab})
    return out


def evaluate():
    sys.path.insert(0, str(HERE.parent / "20261211_experiments" / "scripts"))
    sys.path.insert(0, str(HERE.parent / "20261212_old_vs_upload"))
    import run_all_experiments as R
    from run_compare import page_metrics

    saved = json.loads(RECORDS.read_text(encoding="utf-8"))
    sacred = R.verify_sacred_files()
    old_chunks, old_vecs = R.load_old192()
    old_by_id = {c["chunk_id"]: c for c in old_chunks}
    old_text = {k: c["content"] for k, c in old_by_id.items()}
    golden, dev_ids, _ = R.load_golden()
    vc, rc = R.VectorDiskCache("bge_m3_v1"), R.RerankDiskCache()
    qvecs = vc.encode([q["patient_query"] for q in golden], batch_size=8)

    def dual_old(chunks):
        return [dict(c, knowledge_store="ALL") if int(c["pdf_page"]) in EXPERT_DUAL.get(c["document_tag"], ())
                else c for c in chunks]

    variants = {
        "old192": (old_chunks, old_vecs, True),
        "old192_dual": (dual_old(old_chunks), old_vecs, True),
    }
    for name, kw in [("up_size800", dict(size=800)), ("up_size1200", dict(size=1200)),
                     ("up_size1600", dict(size=1600)), ("up_size2000", dict(size=2000)),
                     ("up_size1200_repair", dict(size=1200, repair=True)),
                     ("up_size1200_dual", dict(size=1200, dual=True))]:
        ch = make_corpus(saved, **kw)
        variants[name] = (ch, None, False)

    specs = [R.ExpSpec("rrf_k15", "RRF rerank15"), R.ExpSpec("rrf_k10", "RRF rerank10", rerank_k=10)]
    results = {}
    for vname, (chunks, vecs, exact) in variants.items():
        if vecs is None:
            vecs = vc.encode([c["content"] for c in chunks], batch_size=8)
        ic = R.IndexedCorpus(vname, chunks, vecs)
        n_dual = sum(c["knowledge_store"] == "ALL" for c in chunks)
        for s in specs:
            r = R.eval_experiment(ic, s, golden, dev_ids, qvecs, old_text, rc, exact_id_possible=exact)
            pm = page_metrics(r, chunks, golden, old_by_id)
            results[f"{vname}/{s.exp_id}"] = {"n_chunks": len(chunks), "n_dual": n_dual, "cover": r["all50"],
                                              **pm, "per_query": r["per_query"]}
            p = pm["page"]
            print(f"{vname:20} {s.exp_id:8} n={len(chunks):3} page H@1={p['hit@1']:.2f} H@3={p['hit@3']:.2f} "
                  f"H@5={p['hit@5']:.2f} MRR={p['mrr@5']:.4f} | cover H@5={r['all50']['hit@5']:.2f}", flush=True)
    R.verify_sacred_files()
    (HERE / "stage1_results.json").write_text(json.dumps({"sacred_sha256": sacred, "results": results},
                                                         ensure_ascii=False, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    build() if sys.argv[1:] == ["build"] else evaluate()
