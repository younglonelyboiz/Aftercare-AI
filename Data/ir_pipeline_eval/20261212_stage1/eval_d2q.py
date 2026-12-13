"""D2Q trên corpus upload so với corpus 192 (có/không D2Q), RRF k15/k10, chấm theo trang + cover."""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "20261211_experiments" / "scripts"))
sys.path.insert(0, str(HERE.parent / "20261212_old_vs_upload"))
import run_all_experiments as R
from run_compare import page_metrics
from run_stage1 import make_corpus

sacred = R.verify_sacred_files()
old_chunks, old_vecs = R.load_old192()
old_by_id = {c["chunk_id"]: c for c in old_chunks}
golden, dev_ids, _ = R.load_golden()
vc, rc = R.VectorDiskCache("bge_m3_v1"), R.RerankDiskCache()
qvecs = vc.encode([q["patient_query"] for q in golden], batch_size=8)
old_hype = {i["chunk_id"]: i["questions"] for i in json.loads((R.ROOT / "Data/hype_questions.json").read_text(encoding="utf-8"))["items"] if i["questions"]}
up = make_corpus(json.loads((HERE / "page_records.json").read_text(encoding="utf-8")), size=1200)
up_hype = {i["chunk_id"]: i["questions"] for i in json.loads((HERE / "upload_d2q_questions.json").read_text(encoding="utf-8"))["items"] if i["questions"]}
corp = {"old192": R.IndexedCorpus("old192", old_chunks, old_vecs, hype_map=old_hype),
        "upload208": R.IndexedCorpus("upload208", up, vc.encode([c["content"] for c in up], batch_size=8), hype_map=up_hype)}
res = {}
for cname, ic in corp.items():
    chunks = old_chunks if cname == "old192" else up
    for d2q in (False, True):
        for k in (15, 10):
            s = R.ExpSpec(f"{cname}_{'d2q_' if d2q else ''}k{k}", "", rerank_k=k, doc2query_bm25=d2q)
            r = R.eval_experiment(ic, s, golden, dev_ids, qvecs, {k2: c["content"] for k2, c in old_by_id.items()}, rc,
                                  exact_id_possible=cname == "old192")
            pm = page_metrics(r, chunks, golden, old_by_id)
            res[s.exp_id] = {"cover": r["all50"], **pm, "per_query": r["per_query"]}
            p, c = pm["page"], r["all50"]
            print(f"{s.exp_id:22} page H@1={p['hit@1']:.2f} H@3={p['hit@3']:.2f} H@5={p['hit@5']:.2f} MRR={p['mrr@5']:.4f}"
                  f" | cover H@1={c['hit@1']:.2f} H@5={c['hit@5']:.2f} MRR={c['mrr@5']:.4f}", flush=True)
R.verify_sacred_files()
(HERE / "d2q_upload_results.json").write_text(json.dumps({"sacred_sha256": sacred, "results": res}, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
