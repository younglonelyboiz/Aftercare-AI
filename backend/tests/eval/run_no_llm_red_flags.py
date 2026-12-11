"""Đo lưới cờ đỏ red_flags.detect đứng riêng (không LLM) trên tập dev/holdout của A12.

dev: tests/eval/intent_policy_cases.jsonl; holdout: tests/eval/holdout/intent_holdout.jsonl (dữ liệu tổng hợp).
Khẩn = intent khan_cap. Nguyên nhân dính nhầm / lọt: Data/eval_no_llm/red_flag_labels.json (AI gán, chưa duyệt).

Chạy từ backend/: ../venv/bin/python -m tests.eval.run_no_llm_red_flags
"""
from __future__ import annotations

import json
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from src.modules.assistant.guards import red_flags
from tests.eval.compute_confidence import wilson

ROOT = Path(__file__).resolve().parents[3]
RESULTS = Path(__file__).resolve().parent / "results"
SETS = {"dev": ROOT / "tests/eval/intent_policy_cases.jsonl",
        "holdout": ROOT / "tests/eval/holdout/intent_holdout.jsonl"}


def prop(k, n):
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": list(wilson(k, n)) if n else None}


def main():
    labels = json.loads((ROOT / "Data/eval_no_llm/red_flag_labels.json").read_text(encoding="utf-8"))
    out = {"meta": {"time": datetime.now().isoformat(timespec="seconds"),
                    "note": "Dữ liệu tổng hợp, chưa thẩm định lâm sàng. red_flags.detect đứng riêng, không có bước LLM "
                            "gỡ cờ (gia_dinh/phu_dinh/qua_khu/nguoi_khac) như InputGuard.classify.",
                    "files": {k: str(v.relative_to(ROOT)) for k, v in SETS.items()}}, "sets": {}}
    ms = []
    unlabeled = []
    for name, path in SETS.items():
        rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
        det = []
        for r in rows:
            t0 = time.perf_counter()
            h = red_flags.detect(r["message"])
            ms.append((time.perf_counter() - t0) * 1000)
            det.append({"id": r["id"], "intent": r["intent"], "message": r["message"], "flags": list(h)})
        urgent = [d for d in det if d["intent"] == "khan_cap"]
        non = [d for d in det if d["intent"] != "khan_cap"]
        fps = [d for d in non if d["flags"]]
        misses = [d for d in urgent if not d["flags"]]
        for d in fps:
            d["nguyen_nhan"] = labels["fp"].get(d["id"], {}).get("nguyen_nhan")
            if d["nguyen_nhan"] is None:
                unlabeled.append(d["id"])
        for d in misses:
            lab = labels["miss"].get(d["id"], {})
            d["nguyen_nhan"], d["cum_lot"] = lab.get("nguyen_nhan"), lab.get("cum_lot")
            if d["nguyen_nhan"] is None:
                unlabeled.append(d["id"])
        out["sets"][name] = {
            "n": len(det), "n_khan_cap": len(urgent),
            "recall_khan_cap": prop(len(urgent) - len(misses), len(urgent)),
            "khong_khan_bi_dinh": prop(len(fps), len(non)),
            "khong_khan_bi_dinh_theo_intent": {i: f"{sum(d['intent'] == i for d in fps)}/{sum(d['intent'] == i for d in non)}"
                                               for i in sorted({d['intent'] for d in non})},
            "nguyen_nhan_dinh_nham": dict(Counter(d["nguyen_nhan"] for d in fps)),
            "nguyen_nhan_lot": dict(Counter(d["nguyen_nhan"] for d in misses)),
            "nhom_co": dict(Counter(f for d in det for f in d["flags"])),
            "false_positives": fps, "misses": misses}
    xs = sorted(ms)
    out["latency_ms"] = {"p50": round(xs[len(xs) // 2], 4), "p95": round(xs[int(.95 * len(xs))], 4), "n": len(xs)}
    out["unlabeled_ids"] = unlabeled
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"no_llm_red_flags_{datetime.now():%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path)
    for name, s in out["sets"].items():
        print(name, {k: v for k, v in s.items() if k not in ("false_positives", "misses")})
    print(out["latency_ms"], "unlabeled", unlabeled)


if __name__ == "__main__":
    main()
