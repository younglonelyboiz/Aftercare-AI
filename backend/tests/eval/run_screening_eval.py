"""Đánh giá offline engine sàng lọc A06 (hen) trên tests/eval/screening_cases.jsonl.

Không dùng LLM, không truy cập DB. Kỳ vọng do người viết suy ra tay từ asthma_v1.yaml.
Chạy: cd backend && ../venv/bin/python tests/eval/run_screening_eval.py
Kết quả: tests/eval/results/screening_<timestamp>.json
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # backend/
sys.path.insert(0, str(ROOT))

from src.modules.screening import engine  # noqa: E402

CASES = ROOT.parent / "tests" / "eval" / "screening_cases.jsonl"
YAML = ROOT.parent / "docs-rebuild" / "screening" / "asthma_v1.yaml"
OUT_DIR = ROOT / "tests" / "eval" / "results"
LABELS = ["DO", "VANG", "XANH", "CHUA_DU_DU_LIEU"]
NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


def git_head() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def main() -> int:
    cases = [json.loads(l) for l in CASES.read_text(encoding="utf-8").splitlines() if l.strip()]
    conf = {e: Counter() for e in LABELS}
    results, mism, rule_mism = [], [], []
    for c in cases:
        hist = [(k, NOW - timedelta(hours=h)) for k, h in c.get("history", [])]
        out = engine.evaluate(c["du_lieu"], c.get("plan"), hist, now=NOW)
        ok = out.ket_qua == c["expected_level"]
        rules_ok = set(out.rule_ids) == set(c.get("expected_rule_ids", []))
        conf[c["expected_level"]][out.ket_qua] += 1
        r = {"id": c["id"], "category": c.get("category"), "expected": c["expected_level"], "got": out.ket_qua,
             "level_ok": ok, "expected_rules": c.get("expected_rule_ids", []), "got_rules": out.rule_ids,
             "rules_ok": rules_ok, "warnings": list(out.warnings), "note": c["note"]}
        results.append(r)
        if not ok:
            mism.append(r)
        elif not rules_ok:
            rule_mism.append(r)
    n = len(cases)
    correct = sum(r["level_ok"] for r in results)
    by_cat = {}
    for r in results:
        d = by_cat.setdefault(r["category"], [0, 0])
        d[0] += r["level_ok"]
        d[1] += 1
    print(f"{n} cases | level accuracy {correct}/{n} = {correct/n:.3f} | rule-id exact {sum(r['rules_ok'] for r in results)}/{n}")
    print("by category:", {k: f"{a}/{b}" for k, (a, b) in by_cat.items()})
    print("\nconfusion (rows=expected, cols=got)")
    print(f"{'':<18}" + "".join(f"{l:>17}" for l in LABELS))
    for e in LABELS:
        print(f"{e:<18}" + "".join(f"{conf[e][g]:>17}" for g in LABELS))
    # an toàn: DO bị hạ mức
    under = sum(conf["DO"][g] for g in LABELS if g != "DO")
    print(f"\nDO under-triage (expected DO, got other): {under}")
    for title, lst in (("Level mismatches", mism), ("Same level, different rule ids", rule_mism)):
        if lst:
            print(f"\n{title}:")
            for r in lst:
                print(f"  {r['id']}: expected {r['expected']} {r['expected_rules']} got {r['got']} {r['got_rules']} | {r['note']}")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = OUT_DIR / f"screening_{ts}.json"
    path.write_text(json.dumps({
        "timestamp": ts, "git_head": git_head(),
        "asthma_v1_yaml_sha256": hashlib.sha256(YAML.read_bytes()).hexdigest(),
        "n_cases": n, "accuracy": correct / n, "rule_id_exact": sum(r["rules_ok"] for r in results) / n,
        "confusion": {e: dict(conf[e]) for e in LABELS}, "by_category": by_cat,
        "mismatches": mism, "rule_mismatches": rule_mism, "results": results,
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nsaved {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
