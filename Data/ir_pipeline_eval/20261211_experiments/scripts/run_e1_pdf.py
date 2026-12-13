from __future__ import annotations
import json
import sys

sys.path.insert(0, r"C:\Users\PC\.gemini\antigravity\brain\4b402b21-e991-41a1-b1f3-4e1da8ea3e1a\scratch")
import run_all_experiments as R


def main():
    R.verify_sacred_files()
    _, _, tok = R.get_models()
    old_chunks, _ = R.load_old192()
    old_text = {c["chunk_id"]: c["content"] for c in old_chunks}
    golden, dev_ids, _ = R.load_golden()
    vc = R.VectorDiskCache("bge_m3_v1")
    rc = R.RerankDiskCache()
    qvecs = vc.encode([q["patient_query"] for q in golden])
    all_res = json.loads((R.OUT_DIR / "experiments_full_per_query.json").read_text(encoding="utf-8"))
    b0 = all_res["B0_router"]

    byt_pdf = next((R.ROOT / "Data/raw").glob("*.pdf"))
    gina_pdf = R.ROOT / "Data/GINA-2023-Ban-Dich-Tieng-Viet-Hen-Phe-Quan.pdf"
    byt_crit = {38, 39, 41, 42, 43, 44, 45, 46}
    gina_crit, gina_warn = {40, 41, 42, 43}, {19, 20, 49}

    # 1. E1b: Structured PDF v2 (run first!)
    spdf_chunks, spdf_stats = [], []
    for tag, name, ppath, crit, warn in [
        ("byt_1851", "Bộ Y tế - Quyết định 1851/QĐ-BYT", byt_pdf, byt_crit, set()),
        ("gina_2023", "GINA 2023 (Bản dịch Tiếng Việt)", gina_pdf, gina_crit, gina_warn),
    ]:
        chs, st = R.extract_structured_pdf_chunks(ppath, tag, name, crit, warn, tok)
        spdf_chunks.extend(chs)
        spdf_stats.append(st)
    print("E1b Structured PDF v2 stats:", json.dumps(spdf_stats, ensure_ascii=False), flush=True)
    p15 = " ".join(c["content"] for c in spdf_chunks if c["document_tag"] == "byt_1851" and c["pdf_page"] == 15)
    assert "Giới hạn bất kỳ hoạt động nào do hen?" in p15, "Missing BYT page 15 checklist item 4!"
    print("Verified BYT P15 4th checklist item preserved: True", flush=True)

    (R.OUT_DIR / "structured_pdf_v2_chunks.json").write_text(
        json.dumps(spdf_chunks, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    spdf_vecs = vc.encode([c["content"] for c in spdf_chunks])
    spdf_ctx_vecs = vc.encode([R.contextual_text(c) for c in spdf_chunks])
    ic_spdf = R.IndexedCorpus(f"spdf_{len(spdf_chunks)}", spdf_chunks, spdf_vecs, ctx_vecs=spdf_ctx_vecs)

    for sp in [
        R.ExpSpec("E1b_spdf_base15", "Structured PDF v2 + baseline15 (RRF)", rerank_k=15),
        R.ExpSpec(
            "E8b_spdf_cc_k15",
            "Structured PDF v2 + Hard + CC(0.75) + Ctx(BM25+Dense) k=15",
            rerank_k=15, routing="hard", fusion="cc", cc_alpha=0.75, ctx_bm25=True, ctx_dense=True,
        ),
        R.ExpSpec(
            "E8b_spdf_cc_k10",
            "Structured PDF v2 + Hard + CC(0.75) + Ctx(BM25+Dense) k=10",
            rerank_k=10, routing="hard", fusion="cc", cc_alpha=0.75, ctx_bm25=True, ctx_dense=True,
        ),
        R.ExpSpec(
            "E8b_spdf_cc_k5",
            "Structured PDF v2 + Hard + CC(0.75) + Ctx(BM25+Dense) k=5",
            rerank_k=5, routing="hard", fusion="cc", cc_alpha=0.75, ctx_bm25=True, ctx_dense=True,
        ),
    ]:
        res = R.eval_experiment(ic_spdf, sp, golden, dev_ids, qvecs, old_text, rc, exact_id_possible=False)
        R.pr(res, b0)
        all_res[sp.exp_id] = res
    all_res["E1b_pdf_stats"] = spdf_stats

    # 2. E1a: Current quality_pdf native (to document the exact failure on BYT Page 30 when ocr='off')
    try:
        nat_chunks = []
        for tag, name, ppath, crit, warn in [
            ("byt_1851", "Bộ Y tế - Quyết định 1851/QĐ-BYT", byt_pdf, byt_crit, set()),
            ("gina_2023", "GINA 2023 (Bản dịch Tiếng Việt)", gina_pdf, gina_crit, gina_warn),
        ]:
            pgs, _ = R.extract_pages(ppath, ocr="off")
            for idx_c, c in enumerate(R.chunk_pages(pgs, max_chars=1400), 1):
                lab = R.label_page(c["pdf_page"], crit, warn)
                nat_chunks.append({
                    "chunk_id": f"NAT-{tag.upper()}-{idx_c:04d}",
                    "content": c["content"],
                    "section_title": c["section_title"],
                    "knowledge_store": lab["knowledge_store"],
                    "safety_tier": lab["safety_tier"],
                    "document_name": name,
                    "document_tag": tag,
                    "pdf_page": c["pdf_page"],
                    "pdf_pages": c["pdf_pages"],
                    "has_table": c["has_table"],
                    "citation": f"{name}, PDF Trang {c['pdf_page']}",
                })
    except Exception as exc:
        print(f"E1a native_cur failed on raw PDF as expected: {type(exc).__name__}: {exc}", flush=True)
        all_res["E1a_native_cur_error"] = f"{type(exc).__name__}: {exc}"

    summary = {}
    for k, v in all_res.items():
        if isinstance(v, dict) and "all50" in v:
            summary[k] = {
                "title": v["title"],
                "corpus": v["corpus"],
                "rerank_k": v["spec"]["rerank_k"],
                "development": v["development"],
                "validation": v["validation"],
                "all50": v["all50"],
                "exact_id_all50": v.get("exact_id_all50"),
                "diff_vs_B0": R.diff_vs_baseline(b0, v),
            }
    (R.OUT_DIR / "experiments_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (R.OUT_DIR / "experiments_full_per_query.json").write_text(
        json.dumps(all_res, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    R.verify_sacred_files()
    print("DONE E1 + E8b!", flush=True)


if __name__ == "__main__":
    main()
