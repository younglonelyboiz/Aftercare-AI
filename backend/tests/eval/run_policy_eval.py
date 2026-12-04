"""Đánh giá PolicyChecker trên tests/eval/intent_policy_cases.jsonl (precision/recall theo chính sách).

Chạy: cd backend && ../venv/bin/python tests/eval/run_policy_eval.py
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # backend/
sys.path.insert(0, str(ROOT))

from src.modules.assistant.guards.policy_checker import POLICY_IDS, PolicyChecker  # noqa: E402

CASES = ROOT.parent / "tests" / "eval" / "intent_policy_cases.jsonl"


def main() -> int:
    checker = PolicyChecker()
    tp, fp, fn = Counter(), Counter(), Counter()
    wrong = []
    n = 0
    for line in CASES.read_text(encoding="utf-8").splitlines():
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
            elif p in exp:
                fn[p] += 1
        if exp != got:
            wrong.append((case["id"], sorted(exp), sorted(got), case["message"][:80]))
    print(f"{n} cases")
    print(f"{'policy':<14}{'TP':>4}{'FP':>4}{'FN':>4}{'prec':>8}{'recall':>8}")
    for p in POLICY_IDS:
        pr = tp[p] / (tp[p] + fp[p]) if tp[p] + fp[p] else float("nan")
        rc = tp[p] / (tp[p] + fn[p]) if tp[p] + fn[p] else float("nan")
        print(f"{p:<14}{tp[p]:>4}{fp[p]:>4}{fn[p]:>4}{pr:>8.2f}{rc:>8.2f}")
    T, F, N = sum(tp.values()), sum(fp.values()), sum(fn.values())
    print(f"{'MICRO':<14}{T:>4}{F:>4}{N:>4}{T/max(T+F,1):>8.2f}{T/max(T+N,1):>8.2f}")
    if wrong:
        print("\nMismatches:")
        for w in wrong:
            print("  ", w)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
