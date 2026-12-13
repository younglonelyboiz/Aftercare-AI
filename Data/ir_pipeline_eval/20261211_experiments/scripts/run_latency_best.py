"""Tái lập chất lượng + đo latency thật (không cache) cho các cấu hình dẫn đầu.

Dùng lại module run_all_experiments.py (phiên Gemini) để đảm bảo cùng harness.
Chạy: python run_latency_best.py <đường dẫn thư mục chứa run_all_experiments.py>
"""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, sys.argv[1])
import run_all_experiments as R  # noqa: E402

import os
import time

import torch

DEVICE = os.getenv("IR_DEVICE", "cpu")
OUT = R.OUT_DIR / f"latency_best_configs_{DEVICE}.json"


def _get_models_dev():
    """Như R.get_models nhưng cho phép GPU; fp16 trên GPU để vừa 4GB VRAM."""
    if not R._MODELS:
        from huggingface_hub import snapshot_download
        from sentence_transformers import CrossEncoder, SentenceTransformer
        from transformers import AutoTokenizer
        kw = {"model_kwargs": {"torch_dtype": torch.float16}} if DEVICE == "cuda" else {}
        t0 = time.perf_counter()
        ep = snapshot_download(R.EMB_MODEL, revision=R.EMB_REV, local_files_only=True)
        emb = SentenceTransformer(ep, device=DEVICE, local_files_only=True, **kw)
        emb.max_seq_length = R.MAX_SEQ_LEN
        t1 = time.perf_counter()
        rp = snapshot_download(R.RR_MODEL, revision=R.RR_REV, local_files_only=True)
        rr = CrossEncoder(rp, device=DEVICE, max_length=R.MAX_SEQ_LEN, local_files_only=True, **kw)
        t2 = time.perf_counter()
        R._MODELS.update(emb=emb, rr=rr, tok=AutoTokenizer.from_pretrained(ep, local_files_only=True),
                         cold_start_ms={"embedder_load_ms": round((t1 - t0) * 1000, 1),
                                        "reranker_load_ms": round((t2 - t1) * 1000, 1)})
    return R._MODELS["emb"], R._MODELS["rr"], R._MODELS["tok"]


R.get_models = _get_models_dev


def main():
    before = R.verify_sacred_files()
    old_chunks, old_vecs = R.load_old192()
    golden, dev_ids, _ = R.load_golden()
    old_text = {c["chunk_id"]: c["content"] for c in old_chunks}
    R.get_models()
    vc = R.VectorDiskCache("bge_m3_v1")
    rr_cache = R.RerankDiskCache()
    qvecs = vc.encode([q["patient_query"] for q in golden], batch_size=8)
    hype = json.loads((R.ROOT / "Data/hype_questions.json").read_text(encoding="utf-8"))
    hype_map = {it["chunk_id"]: it["questions"] for it in hype["items"] if it.get("questions")}
    ic = R.IndexedCorpus("old192", old_chunks, old_vecs, hype_map=hype_map)

    S = R.ExpSpec
    cfgs = {
        "B0_baseline15": S("B0", "baseline15"),
        "E4b_cc75_k15": S("cc75", "CC 0.75", fusion="cc", cc_alpha=0.75),
        "E8_alg_k15": S("alg15", "Hard+CC0.75+CtxBM25", fusion="cc", cc_alpha=0.75, ctx_bm25=True),
        "E8_alg_k10": S("alg10", "Hard+CC0.75+CtxBM25 k10", fusion="cc", cc_alpha=0.75, ctx_bm25=True, rerank_k=10),
        "E8_d2q_cc_k15": S("d2q15", "+D2Q", fusion="cc", cc_alpha=0.75, ctx_bm25=True, doc2query_bm25=True),
        "E8_d2q_cc_k10": S("d2q10", "+D2Q k10", fusion="cc", cc_alpha=0.75, ctx_bm25=True, doc2query_bm25=True, rerank_k=10),
    }
    quality = {}
    for name, spec in cfgs.items():
        r = R.eval_experiment(ic, spec, golden, dev_ids, qvecs, old_text, rr_cache)
        quality[name] = {k: r[k] for k in ("development", "validation", "all50")}
        a = r["all50"]
        print(f"{name:16} H1={a['hit@1']:.2f} H3={a['hit@3']:.2f} H5={a['hit@5']:.2f} MRR={a['mrr@5']:.4f} Cand={a['candidate_hit']:.2f}", flush=True)
    rr_cache.flush()

    lat = R.measure_latency_interleaved(
        [(n, ic, s, False) for n, s in cfgs.items()],
        [q["patient_query"] for q in golden],
        n_passes=3,
    )
    import platform, torch, sentence_transformers, transformers
    env = {
        "device": DEVICE, "dtype": "fp16" if DEVICE == "cuda" else "fp32",
        "gpu": torch.cuda.get_device_name(0) if DEVICE == "cuda" else None,
        "cpu": platform.processor(), "logical_cpus": __import__("os").cpu_count(),
        "torch": torch.__version__, "threads": torch.get_num_threads(),
        "sentence_transformers": sentence_transformers.__version__, "transformers": transformers.__version__,
        "max_seq_len": R.MAX_SEQ_LEN, "rerank_batch_size": 4, "emb_rev": R.EMB_REV, "rr_rev": R.RR_REV,
        "note": "warm model, no vector/rerank cache, 3 passes x 50 queries, config order reversed on odd passes",
    }
    after = R.verify_sacred_files()
    OUT.write_text(json.dumps({"env": env, "quality": quality, "latency": lat,
                               "sacred_sha_before": before, "sacred_sha_after": after},
                              indent=2, ensure_ascii=False), encoding="utf-8")
    for n, c in lat["configs"].items():
        print(f"{n:16} total p50={c['total_ms']['p50']:.0f} p95={c['total_ms']['p95']:.0f} | rerank p50={c['rerank_ms']['p50']:.0f} | embed p50={c['embed_ms']['p50']:.0f}")
    print("cold start:", lat["cold_start"])


if __name__ == "__main__":
    main()
