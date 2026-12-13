"""Doc2Query trên corpus 192: tách tác động D2Q khỏi Contextual BM25, so ở cùng fusion và cùng ngân sách rerank.

Chạy: python run_d2q.py   (dùng harness ../20261211_experiments/scripts/run_all_experiments.py)
"""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261211_experiments" / "scripts"))
import numpy as np  # noqa: E402
import run_all_experiments as R  # noqa: E402
from run_all_experiments import ExpSpec  # noqa: E402

sacred = R.verify_sacred_files()
old_chunks, old_vecs = R.load_old192()
text_by_id = {c["chunk_id"]: c["content"] for c in old_chunks}
golden, dev_ids, _ = R.load_golden()
vec_cache, rr_cache = R.VectorDiskCache("bge_m3_v1"), R.RerankDiskCache()
qvecs = vec_cache.encode([q["patient_query"] for q in golden], batch_size=8)
hype_raw = json.loads((R.ROOT / "Data/hype_questions.json").read_text(encoding="utf-8"))
hype_map = {it["chunk_id"]: it["questions"] for it in hype_raw["items"] if it.get("questions")}
idx = {c["chunk_id"]: i for i, c in enumerate(old_chunks)}
hq_t, hq_p = [], []
for cid, qs in hype_map.items():
    for q in qs:
        hq_t.append(q)
        hq_p.append(idx[cid])
hq_v = vec_cache.encode(hq_t, batch_size=16)
hq_p = np.array(hq_p, dtype=np.int32)
ic = R.IndexedCorpus("old192", old_chunks, old_vecs,
                     ctx_vecs=vec_cache.encode([R.contextual_text(c) for c in old_chunks], batch_size=8),
                     hype_map=hype_map, hype_vecs_info=(hq_v, hq_p, np.sum(hq_v * old_vecs[hq_p], axis=1)))

specs = [ExpSpec("B0_rrf_k15", "Baseline RRF k15")]
for k in (15, 10):
    specs += [
        ExpSpec(f"RRF_d2q_k{k}", f"RRF + D2Q k{k}", rerank_k=k, doc2query_bm25=True),
        ExpSpec(f"CC_k{k}", f"CC0.75 k{k}", rerank_k=k, fusion="cc", cc_alpha=0.75),
        ExpSpec(f"CC_d2q_k{k}", f"CC0.75 + D2Q k{k}", rerank_k=k, fusion="cc", cc_alpha=0.75, doc2query_bm25=True),
    ]
specs.insert(1, ExpSpec("B0_rrf_k10", "Baseline RRF k10", rerank_k=10))

out, base = {}, None
for s in specs:
    r = R.eval_experiment(ic, s, golden, dev_ids, qvecs, text_by_id, rr_cache)
    base = base or r
    R.pr(r, base)
    out[s.exp_id] = r
R.verify_sacred_files()
(HERE / "d2q_results.json").write_text(json.dumps({"sacred_sha256": sacred, "results": out}, ensure_ascii=False,
                                                  indent=1, default=str), encoding="utf-8")
