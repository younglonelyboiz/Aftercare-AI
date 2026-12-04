"""Đánh giá PolicyChecker (precision/recall theo chính sách), tất định, không gọi LLM.

Chạy: cd backend && ../venv/bin/python tests/eval/run_policy_eval.py [--cases <file>] [--tag dev|holdout]
Mặc định đọc tests/eval/intent_policy_cases.jsonl (thư mục gốc repo); kết quả ghi vào
backend/tests/eval/results/policy_<tag>_<thời gian>.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # backend/
sys.path.insert(0, str(ROOT))

from src.modules.assistant.guards.policy_checker import POLICY_IDS, PolicyChecker  # noqa: E402

DEFAULT_CASES = "tests/eval/intent_policy_cases.jsonl"


def _path(p: str) -> Path:
    q = Path(p)
    if q.is_absolute() or q.exists():
        return q
    return ROOT.parent / p  # tương đối so với thư mục gốc repo


def _prf(t: int, f: int, n: int) -> tuple[float, float]:
    return (t / (t + f) if t + f else float("nan"), t / (t + n) if t + n else float("nan"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=DEFAULT_CASES)
    ap.add_argument("--tag", default="dev")
    a = ap.parse_args()

    checker = PolicyChecker()
    tp, fp, fn = Counter(), Counter(), Counter()
    wrong, fp_list, fn_list = [], [], []
    n = 0
    for line in _path(a.cases).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        case = json.loads(line)
        n += 1
        exp = set(case.get("policy_hits") or [])
        got = {h.rule_id for h in checker.check(case["message"])}
        for p in POLICY_IDS:
            if p in exp and p in got:
                tp[p] += 1
            elif p in got:
                fp[p] += 1
                fp_list.append({"id": case["id"], "rule": p, "message": case["message"]})
            elif p in exp:
                fn[p] += 1
                fn_list.append({"id": case["id"], "rule": p, "message": case["message"]})
        if exp != got:
            wrong.append((case["id"], sorted(exp), sorted(got), case["message"][:80]))
    print(f"{n} cases ({a.tag}: {a.cases})")
    print(f"{'policy':<14}{'TP':>4}{'FP':>4}{'FN':>4}{'prec':>8}{'recall':>8}")
    per = {}
    for p in POLICY_IDS:
        pr, rc = _prf(tp[p], fp[p], fn[p])
        per[p] = {"tp": tp[p], "fp": fp[p], "fn": fn[p], "precision": pr, "recall": rc}
        print(f"{p:<14}{tp[p]:>4}{fp[p]:>4}{fn[p]:>4}{pr:>8.2f}{rc:>8.2f}")
    T, F, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    mp, mr = T / max(T + F, 1), T / max(T + N, 1)
    print(f"{'MICRO':<14}{T:>4}{F:>4}{N:>4}{mp:>8.2f}{mr:>8.2f}")
    # Macro: trung bình theo luật, bỏ luật không có mẫu (nan)
    valid = lambda k: [v[k] for v in per.values() if v[k] == v[k]]  # noqa: E731
    macro_p = sum(valid("precision")) / max(len(valid("precision")), 1)
    macro_r = sum(valid("recall")) / max(len(valid("recall")), 1)
    print(f"{'MACRO':<14}{'':>12}{macro_p:>8.2f}{macro_r:>8.2f}")
    if wrong:
        print("\nMismatches:")
        for w in wrong:
            print("  ", w)

    res = Path(__file__).parent / "results"
    res.mkdir(exist_ok=True)
    out = {"tag": a.tag, "cases_file": a.cases, "n": n, "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "per_rule": per, "micro": {"tp": T, "fp": F, "fn": N, "precision": mp, "recall": mr},
           "macro": {"precision": macro_p, "recall": macro_r}, "false_positives": fp_list, "false_negatives": fn_list}
    path = res / f"policy_{a.tag}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("saved", path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
