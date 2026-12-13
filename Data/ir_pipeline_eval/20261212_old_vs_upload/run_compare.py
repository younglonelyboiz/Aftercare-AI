"""Cách cũ (corpus 192) so với cách mới (đường upload hiện tại) trên cùng 50 câu, cùng harness.

Cách mới = backend extract_chunks() mặc định (verified_docling: Docling từng trang + page_chunker),
nhãn kho theo đúng dải trang của corpus 192. Chấm 3 kiểu relevance để tách thiên lệch COVER:
  cover : COVER(chunk, gold) >= 0.5           (tiêu chí cũ, thiên về cách chia 192)
  contain: chunk chứa >= 50% bigram của gold   (không phạt chunk to hơn)
  page  : cùng tài liệu và có chung trang PDF với gold

Chạy bằng venv có CUDA:  D:/venv-gpu/Scripts/python.exe run_compare.py
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE.parent / "20261211_experiments" / "scripts"))
sys.path.insert(0, str(ROOT / "backend"))
if sys.argv[1:] != ["build"]:
    import run_all_experiments as R  # noqa: E402
    from run_all_experiments import ExpSpec  # noqa: E402

LABELS = {  # giống run_e1_pdf.py và dữ liệu 192
    "byt_1851": ("Bộ Y tế - Quyết định 1851/QĐ-BYT", next((ROOT / "Data/raw").glob("H*ng-d*n*.pdf")),
                 {38, 39, 41, 42, 43, 44, 45, 46}, set()),
    "gina_2023": ("GINA 2023 (Bản dịch Tiếng Việt)", ROOT / "Data/GINA-2023-Ban-Dich-Tieng-Viet-Hen-Phe-Quan.pdf",
                  {40, 41, 42, 43}, {19, 20, 49}),
}


def build_upload_corpus():
    from src.modules.knowledge.ingest.extract import extract_chunks
    from src.modules.knowledge.ingest.labeler import label_page
    out, stats = [], {}
    for tag, (name, pdf, crit, warn) in LABELS.items():
        t = time.time()
        raw = extract_chunks(pdf)
        stats[tag] = {"chunks": len(raw), "seconds": round(time.time() - t, 1)}
        for i, c in enumerate(raw, 1):
            page = c.pdf_page or 0
            lab = label_page(page, crit, warn)
            out.append({"chunk_id": f"UPL-{tag.upper()}-P{page:02d}-{i:03d}", "content": c.content,
                        "section_title": c.section_title or "", "document_name": name, "document_tag": tag,
                        "pdf_page": page, "pdf_pages": c.source_meta.get("pdf_pages", [page]),
                        "has_table": c.has_table, "citation": f"{name}, PDF Trang {page}", **lab})
    return out, stats


def page_metrics(res, corpus, golden, old_by_id):
    """Chấm lại top5 theo contain / page từ per_query của harness."""
    by_id = {c["chunk_id"]: c for c in corpus}
    out = {}
    for mode in ("contain", "page"):
        h1 = h3 = h5 = 0
        mrr = 0.0
        for q, row in zip(golden, res["per_query"]):
            golds = [old_by_id[g] for g in q["ground_truth_chunk_ids"] if g in old_by_id]
            rank = None
            for r, cid in enumerate(row["top5_ids"], 1):
                c = by_id[cid]
                if mode == "page":
                    pages = set(int(p) for p in (c.get("pdf_pages") or [c["pdf_page"]]))
                    ok = any(g["document_tag"] == c["document_tag"] and int(g["pdf_page"]) in pages for g in golds)
                else:
                    cb = R.bigrams_set(c["content"])
                    ok = any(len(cb & R.bigrams_set(g["content"])) / max(1, len(R.bigrams_set(g["content"]))) >= 0.5
                             for g in golds)
                if ok:
                    rank = r
                    break
            h1 += rank == 1
            h3 += rank is not None and rank <= 3
            h5 += rank is not None
            mrr += 1 / rank if rank else 0
        n = len(golden)
        out[mode] = {"hit@1": h1 / n, "hit@3": h3 / n, "hit@5": h5 / n, "mrr@5": round(mrr / n, 4)}
    return out


def main():
    sacred = R.verify_sacred_files()
    old_chunks, old_vecs = R.load_old192()
    old_by_id = {c["chunk_id"]: c for c in old_chunks}
    old_text = {k: c["content"] for k, c in old_by_id.items()}
    golden, dev_ids, _ = R.load_golden()
    vc, rc = R.VectorDiskCache("bge_m3_v1"), R.RerankDiskCache()
    qvecs = vc.encode([q["patient_query"] for q in golden], batch_size=8)

    # Dựng corpus trong tiến trình riêng (`run_compare.py build`): nạp Docling sau torch/harness gây lỗi DLL.
    saved = json.loads((HERE / "upload_corpus_chunks.json").read_text(encoding="utf-8"))
    new_chunks, stats = saved["chunks"], saved["stats"]
    print("upload corpus:", stats, "total", len(new_chunks), flush=True)
    new_vecs = vc.encode([c["content"] for c in new_chunks], batch_size=8)

    corpora = {
        "old192": (R.IndexedCorpus("old192", old_chunks, old_vecs), old_chunks, True),
        "upload": (R.IndexedCorpus(f"upload{len(new_chunks)}", new_chunks, new_vecs), new_chunks, False),
    }
    specs = [R.ExpSpec("rrf_k15", "RRF rerank15"), R.ExpSpec("rrf_k10", "RRF rerank10 (production CPU)", rerank_k=10),
             R.ExpSpec("cc_k15", "CC0.75 rerank15", fusion="cc", cc_alpha=0.75)]
    results = {}
    for cname, (ic, chunks, exact) in corpora.items():
        for s in specs:
            r = R.eval_experiment(ic, s, golden, dev_ids, qvecs, old_text, rc, exact_id_possible=exact)
            R.pr(r)
            r["relevance_variants"] = {"cover": r["all50"], **page_metrics(r, chunks, golden, old_by_id)}
            results[f"{cname}/{s.exp_id}"] = r
    R.verify_sacred_files()
    (HERE / "compare_results.json").write_text(json.dumps(
        {"sacred_sha256": sacred, "upload_stats": stats, "results": results}, ensure_ascii=False, indent=1,
        default=str), encoding="utf-8")
    print("\n=== Tóm tắt (all50) ===")
    for k, r in results.items():
        for mode, m in r["relevance_variants"].items():
            print(f"{k:16} {mode:8} H@1={m['hit@1']:.2f} H@3={m['hit@3']:.2f} H@5={m['hit@5']:.2f} MRR={m['mrr@5']:.4f}")


if __name__ == "__main__":
    if sys.argv[1:] == ["build"]:
        chunks, st = build_upload_corpus()
        (HERE / "upload_corpus_chunks.json").write_text(json.dumps({"stats": st, "chunks": chunks},
                                                                   ensure_ascii=False, indent=1), encoding="utf-8")
        print("built", st, len(chunks))
    else:
        main()
