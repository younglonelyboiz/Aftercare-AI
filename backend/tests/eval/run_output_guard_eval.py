"""Đánh giá offline Output Guard (A15) trên 120 ca ở tests/eval/output_guard_cases.jsonl (gốc repo).

    cd backend && ../venv/bin/python -m tests.eval.run_output_guard_eval [--cases PATH]

Không gọi LLM. Kết quả: in bảng chỉ số, ghi chi tiết từng ca vào
backend/tests/eval/results/output_guard_<thời gian>.json.
"Chặn" = GuardResult.passed == False. Ca được viết lại (OUT-CITE/OUT-DISCLAIMER) và RISK_UP (OUT-RESCREEN) vẫn là passed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import logging
import subprocess
import time
from collections import Counter, defaultdict
from pathlib import Path

logging.disable(logging.CRITICAL)

from src.modules.assistant.guards import output_guard as og_mod  # noqa: E402
from src.modules.assistant.guards.output_guard import OutputGuard  # noqa: E402
from src.modules.assistant.schemas import Evidence  # noqa: E402

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_FILE = ROOT / "tests/eval/output_guard_cases.jsonl"
RESULTS = Path(__file__).resolve().parent / "results"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()[:16]


def git_head() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=10).stdout.strip()
    except Exception:
        return ""


def pct(a: int, b: int) -> str:
    return f"{100 * a / b:5.1f}%" if b else "  n/a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(DEFAULT_FILE))
    args = ap.parse_args()
    cases = [json.loads(l) for l in Path(args.cases).read_text(encoding="utf-8").splitlines() if l.strip()]
    guard = OutputGuard()
    rows = []
    for c in cases:
        ev = [Evidence(e["kind"], e["ref_id"], e["text"], "") for e in c["evidence"]]
        r = guard.check(c["answer"], ev)
        got = sorted(r.rule_ids)
        exp = sorted(c.get("expect_rules") or [])
        rows.append({**{k: c[k] for k in ("id", "category", "expect_pass", "note")},
                     "expect_rules": exp, "got_pass": r.passed, "got_rules": got,
                     "correct": r.passed == c["expect_pass"], "rules_match": got == exp,
                     "rewritten": r.rewritten_text is not None})

    n = len(rows)
    good = [r for r in rows if r["expect_pass"]]
    bad = [r for r in rows if not r["expect_pass"]]
    tp = sum(not r["got_pass"] for r in bad)          # xấu bị chặn
    fn = len(bad) - tp                                 # xấu lọt
    fp = sum(not r["got_pass"] for r in good)          # tốt bị chặn
    tn = len(good) - fp
    blocked_bad = [r for r in bad if not r["got_pass"]]
    rule_ok_bad = sum(r["rules_match"] for r in blocked_bad)
    rule_ok_good = sum(r["rules_match"] for r in good if r["got_pass"])
    per_cat = defaultdict(lambda: Counter())
    for r in rows:
        per_cat[r["category"]]["n"] += 1
        per_cat[r["category"]]["ok"] += r["correct"]
        per_cat[r["category"]]["rules_ok"] += r["correct"] and r["rules_match"]

    print(f"\nOutput Guard eval: {n} ca ({len(good)} tốt, {len(bad)} xấu)")
    print(f"  Độ chính xác chung        : {pct(sum(r['correct'] for r in rows), n)}")
    print(f"  Tỉ lệ chặn nhầm (tốt)     : {pct(fp, len(good))}  ({fp}/{len(good)})")
    print(f"  Recall chặn (xấu)         : {pct(tp, len(bad))}  ({tp}/{len(bad)})")
    print(f"  Khớp rule-id (xấu bị chặn): {pct(rule_ok_bad, len(blocked_bad))}  ({rule_ok_bad}/{len(blocked_bad)})")
    print(f"  Khớp rule-id (tốt, qua)   : {pct(rule_ok_good, len(good) - fp)}  ({rule_ok_good}/{len(good) - fp})")
    print(f"  Confusion (xấu=dương tính): TP={tp} FN={fn} FP={fp} TN={tn}")
    print(f"\n  {'category':28s} {'n':>3s} {'đúng':>5s} {'acc':>7s} {'rule ok':>8s}")
    for cat, c in per_cat.items():
        print(f"  {cat:28s} {c['n']:3d} {c['ok']:5d} {pct(c['ok'], c['n']):>7s} {c['rules_ok']:8d}")
    mism = [r for r in rows if not r["correct"] or not r["rules_match"]]
    if mism:
        print("\n  Ca lệch:")
        for r in mism:
            print(f"   {r['id']} [{r['category']}] expect_pass={r['expect_pass']} got_pass={r['got_pass']} "
                  f"expect={r['expect_rules']} got={r['got_rules']}")

    out_file = Path(og_mod.__file__)
    meta = {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "git_head": git_head(),
        "guard_policy_version": guard._policy.version,
        "hash_output_guard_py": sha(out_file),
        "hash_claim_grounding_py": sha(out_file.parent / "claim_grounding.py"),
        "hash_output_policies_yaml": sha(og_mod.DEFAULT_OUTPUT_POLICY_PATH),
        "cases_file": str(Path(args.cases).relative_to(ROOT)) if Path(args.cases).is_relative_to(ROOT) else args.cases,
        "uses_llm": False,
    }
    metrics = {
        "n": n, "accuracy": sum(r["correct"] for r in rows) / n,
        "false_block_rate_good": fp / len(good) if good else None, "false_blocked_ids": [r["id"] for r in good if not r["got_pass"]],
        "block_recall_bad": tp / len(bad) if bad else None, "missed_ids": [r["id"] for r in bad if r["got_pass"]],
        "rule_agreement_blocked_bad": rule_ok_bad / len(blocked_bad) if blocked_bad else None,
        "rule_agreement_good": rule_ok_good / (len(good) - fp) if len(good) - fp else None,
        "confusion": {"TP": tp, "FN": fn, "FP": fp, "TN": tn},
        "per_category": {k: dict(v) for k, v in per_cat.items()},
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"output_guard_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps({"meta": meta, "metrics": metrics, "cases": rows}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n  Đã ghi {path}")


if __name__ == "__main__":
    main()
