"""Đánh giá PgVectorRetriever thật (DB + model) trên 50 câu golden: RRF vs CC.

Chạy từ thư mục backend/ với POSTGRES_DB trỏ tới DB đã nạp 192 chunk:
  POSTGRES_DB=aftercare_rebuild python ../Data/ir_pipeline_eval/20261211_experiments/scripts/eval_production_retriever.py
Đánh giá theo đúng chunk_id (exact id), khớp với COVER trên corpus 192.
"""
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, os.getcwd())
ROOT = Path(__file__).resolve().parents[4]
OUT = Path(__file__).resolve().parents[1] / "production_retriever_eval.json"

from src.modules.knowledge.retriever import PgVectorRetriever  # noqa: E402


def main():
    golden = json.loads((ROOT / "Data/golden_dataset_v2.json").read_text(encoding="utf-8"))
    r = PgVectorRetriever()
    r.retrieve("khởi động", top_k=5)  # warm
    report = {}
    for fusion in ("rrf", "cc"):
        os.environ["IR_FUSION"] = fusion
        ranks, times = [], []
        for q in golden:
            t0 = time.perf_counter()
            out = r.retrieve(q["patient_query"], top_k=5)
            times.append((time.perf_counter() - t0) * 1000)
            gold = set(q["ground_truth_chunk_ids"])
            ids = [o["chunk_id"] for o in out]
            ranks.append(next((i + 1 for i, c in enumerate(ids) if c in gold), None))
        n = len(ranks)
        hit = lambda k: sum(1 for x in ranks if x and x <= k) / n  # noqa: E731
        times.sort()
        report[fusion] = {
            "hit@1": hit(1), "hit@3": hit(3), "hit@5": hit(5),
            "mrr@5": round(sum(1 / x for x in ranks if x) / n, 5),
            "p50_ms": round(times[n // 2], 1), "p95_ms": round(times[int(n * 0.95) - 1], 1),
            "per_query_rank": {q["test_case_id"]: k for q, k in zip(golden, ranks)},
        }
        m = report[fusion]
        print(f"{fusion}: H1={m['hit@1']:.2f} H3={m['hit@3']:.2f} H5={m['hit@5']:.2f} "
              f"MRR={m['mrr@5']:.4f} p50={m['p50_ms']}ms p95={m['p95_ms']}ms", flush=True)
    OUT.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
