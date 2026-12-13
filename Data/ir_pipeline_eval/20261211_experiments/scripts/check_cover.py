import json, sys
sys.path.insert(0, r"C:\Users\PC\.gemini\antigravity\brain\4b402b21-e991-41a1-b1f3-4e1da8ea3e1a\scratch")
import run_all_experiments as R

old_chunks, _ = R.load_old192()
old_map = {c["chunk_id"]: c for c in old_chunks}
spdf = json.loads((R.OUT_DIR / "structured_pdf_v2_chunks.json").read_text(encoding="utf-8"))
all_res = json.loads((R.OUT_DIR / "experiments_full_per_query.json").read_text(encoding="utf-8"))
golden, _, _ = R.load_golden()

for qid in ["TC03", "TC09", "TC16", "TC33"]:
    q = next(x for x in golden if x["test_case_id"] == qid)
    row = next(r for r in all_res["E8b_spdf_cc_k15"]["per_query"] if r["id"] == qid)
    print(f"=== {qid} | top5={row['top5_ids']} | golds={q['ground_truth_chunk_ids']} ===")
    for gid in q["ground_truth_chunk_ids"]:
        gc = old_map[gid]
        gb = R.bigrams_set(gc["content"])
        same_pg = [c for c in spdf if c["document_tag"] == gc["document_tag"] and c["pdf_page"] == gc["pdf_page"]]
        for sc in same_pg:
            sb = R.bigrams_set(sc["content"])
            prec_cov = len(sb & gb) / max(1, len(sb))
            rec_cov = len(sb & gb) / max(1, len(gb))
            print(f"  {gid} ({len(gc['content'])} ch) vs {sc['chunk_id']} ({len(sc['content'])} ch): COVER(cand)={prec_cov:.3f}, GOLD_CONTAINED={rec_cov:.3f}")

# Also recompute metrics on E1b and E8b under:
# (1) legacy COVER(cand) >= 0.5 (penalizes larger chunks!)
# (2) GOLD_CONTAINED(gold) >= 0.5 (does retrieved chunk contain >=50% of the gold passage?)
# (3) page-level relevance (does retrieved chunk match doc_tag + pdf_page of a gold chunk?)
spdf_map = {c["chunk_id"]: c for c in spdf}
for exp_key in ["E1b_spdf_base15", "E8b_spdf_cc_k15", "E8b_spdf_cc_k10"]:
    rows = all_res[exp_key]["per_query"]
    h1_g, h3_g, h5_g, mrr_g = 0, 0, 0, 0.0
    h1_p, h5_p = 0, 0
    for q, r in zip(golden, rows):
        golds = [old_map[g] for g in q["ground_truth_chunk_ids"] if g in old_map]
        rank_g, rank_p = None, None
        for rk, cid in enumerate(r["top5_ids"], 1):
            sc = spdf_map[cid]
            sb = R.bigrams_set(sc["content"])
            if rank_g is None and any(len(sb & R.bigrams_set(gc["content"])) / max(1, len(R.bigrams_set(gc["content"]))) >= 0.5 for gc in golds):
                rank_g = rk
            if rank_p is None and any(sc["document_tag"] == gc["document_tag"] and sc["pdf_page"] == gc["pdf_page"] for gc in golds):
                rank_p = rk
        if rank_g == 1: h1_g += 1
        if rank_g and rank_g <= 3: h3_g += 1
        if rank_g and rank_g <= 5: h5_g += 1; mrr_g += 1.0 / rank_g
        if rank_p == 1: h1_p += 1
        if rank_p and rank_p <= 5: h5_p += 1
    n = len(golden)
    print(f"[{exp_key}] GOLD_CONTAINED>=0.5: H@1={h1_g/n*100:.1f}% H@3={h3_g/n*100:.1f}% H@5={h5_g/n*100:.1f}% MRR={mrr_g/n:.5f} | PAGE_MATCH: H@1={h1_p/n*100:.1f}% H@5={h5_p/n*100:.1f}%")
