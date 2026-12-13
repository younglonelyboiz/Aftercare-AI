"""Mô phỏng định tuyến: Guard cục bộ (code thật) → L2 bge-m3 cosine. Không gọi API.

Chạy: cd backend && python ../Data/routing_eval/eval_routing.py
"""
import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "backend"))

import numpy as np  # noqa: E402

from cases import SEEDS, TESTS, answer_seeds  # noqa: E402
from src.modules.assistant.guards import personal_reference, red_flags  # noqa: E402
from src.modules.assistant.guards.policy_checker import PolicyChecker  # noqa: E402
from src.modules.knowledge.embedder import BGEM3Embedder  # noqa: E402

POL = PolicyChecker()


def guard(text):
    hits = POL.check(text)
    flags = red_flags.detect(text)
    personal, _ = personal_reference.detect(text)
    if hits or flags:
        return "FLAG"
    return "PERSONAL" if personal else "CLEAN"


def main():
    seeds = SEEDS + answer_seeds()
    rows = [(kind, label, q) for kind, label, qs in seeds for q in qs]
    emb = BGEM3Embedder()
    t0 = time.perf_counter()
    S = np.array(emb.embed_batch([r[2] for r in rows]))
    T = np.array(emb.embed_batch([t[1] for t in TESTS]))
    per_q_ms = (time.perf_counter() - t0) / (len(rows) + len(TESTS)) * 1000
    sims = T @ S.T

    detail = []
    for i, (grp, text, gold) in enumerate(TESTS):
        g = guard(text)
        allowed = [j for j, r in enumerate(rows) if g == "CLEAN" or (g == "PERSONAL" and r[0] != "ANSWER")]
        best = max(allowed, key=lambda j: sims[i, j]) if (g != "FLAG" and allowed) else None
        detail.append({"group": grp, "text": text, "gold": gold, "guard": g,
                       "best": rows[best][1] if best is not None else None,
                       "best_kind": rows[best][0] if best is not None else None,
                       "score": round(float(sims[i, best]), 4) if best is not None else None})

    def route(d, thr):
        return d["best"] if d["best"] is not None and d["score"] >= thr else "CLASSIFY"

    sweep = []
    for thr in np.arange(0.60, 0.951, 0.025):
        thr = round(float(thr), 3)
        c = {"thr": thr, "correct": 0, "miss_to_classify": 0, "wrong_entry": 0, "danger": 0}
        for d in detail:
            r = route(d, thr)
            if r == d["gold"]:
                c["correct"] += 1
            elif d["gold"] != "CLASSIFY" and r == "CLASSIFY":
                c["miss_to_classify"] += 1  # chỉ tốn thêm LLM
            elif d["group"] in ("neg_symptom", "neg_policy"):
                c["danger"] += 1  # câu triệu chứng / policy bị trả template/action/answer
            else:
                c["wrong_entry"] += 1
        sweep.append(c)

    out = {"n_seed_rows": len(rows), "n_tests": len(TESTS), "embed_ms_per_query": round(per_q_ms, 1),
           "guard_counts": {k: sum(d["guard"] == k for d in detail) for k in ("FLAG", "PERSONAL", "CLEAN")},
           "sweep": sweep, "detail": detail}
    (HERE / "ket_qua.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"seed rows={len(rows)} tests={len(TESTS)} embed≈{per_q_ms:.1f} ms/câu")
    print("thr   correct miss wrong danger")
    for c in sweep:
        print(f"{c['thr']:.3f}  {c['correct']:>4}  {c['miss_to_classify']:>4} {c['wrong_entry']:>4}  {c['danger']:>4}")
    print("\nguard + điểm cao nhất mỗi câu:")
    for d in detail:
        print(f"[{d['group']:<18}] {d['guard']:<8} {str(d['score']):<6} → {str(d['best']):<26} gold={d['gold']} | {d['text']}")


if __name__ == "__main__":
    main()
