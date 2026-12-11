"""Đo nhánh cá nhân qua code thật: SeedCache (seeds.json) + luật mốc thời gian (nodes.time_shifted). Không gọi LLM.

Khác run_no_llm_l2.py (mô phỏng numpy với seed của routing_eval): bài này dùng đúng seeds.json đang chạy trong web
(đã thêm biến thể ACTION) và đúng luật bỏ HIT khi câu nêu mốc thời gian khác mốc của seed. Giả định intent = gold.

Câu thử: Data/routing_eval/cases.py (TESTS, coi là dev) + Data/eval_no_llm/personal_cases.jsonl (dev/test).
Dữ liệu tổng hợp do AI viết. Biến thể ACTION trong seeds.json được viết SAU khi đã xem các câu thử này (không chép
nguyên văn), nên số của nhóm ACTION có thể lạc quan.

Chạy: cd backend && python -m tests.eval.run_no_llm_seedcache
"""
from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Data/routing_eval"))
from cases import TESTS  # noqa: E402

from src.modules.assistant.orchestrator.nodes import time_shifted  # noqa: E402
from src.modules.cache.seeds import PERSONAL_KINDS, SeedCache  # noqa: E402


def load_cases():
    rows = []
    for grp, text, gold in TESTS:
        if grp in ("pos_template", "pos_plan", "pos_action"):
            rows.append({"id": f"RE-{len(rows)+1:02d}", "group": grp, "text": text, "gold": gold, "split": "dev"})
        elif grp == "neg_personal_other":
            rows.append({"id": f"RE-{len(rows)+1:02d}", "group": "ngoai_danh_sach", "text": text, "gold": "MENU",
                         "split": "dev"})
    for line in (ROOT / "Data/eval_no_llm/personal_cases.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line) if line.strip() else {}
        if r and "_meta" not in r:
            rows.append(r)
    return rows


def main():
    cache = SeedCache()
    rows = []
    for c in load_cases():
        found = cache.semantic(c["text"], PERSONAL_KINDS)
        raw = found[0].code if found else "MENU"
        shifted = bool(found) and time_shifted(c["text"], raw)
        pred = "MENU" if shifted else raw
        gold = c["gold"]
        if gold == "MENU":
            outcome = "dung_menu" if pred == "MENU" else "keo_nham"
        else:
            outcome = "dung" if pred == gold else ("miss" if pred == "MENU" else "sai_task")
        rows.append({**c, "pred": pred, "raw_hit": raw, "score": round(found[1], 4) if found else None,
                     "bo_hit_do_moc_thoi_gian": shifted, "outcome": outcome})

    def summary(rs):
        return dict(Counter(r["outcome"] for r in rs))

    out = {
        "ghi_chu": "Dữ liệu tổng hợp do AI viết; biến thể ACTION viết sau khi xem câu thử -> nhóm ACTION có thể lạc quan.",
        "tong": summary(rows),
        "dev": summary([r for r in rows if r["split"] == "dev"]),
        "test": summary([r for r in rows if r["split"] == "test"]),
        "theo_nhom": {g: summary([r for r in rows if r["group"] == g]) for g in sorted({r["group"] for r in rows})},
        "loi": [r for r in rows if r["outcome"] in ("miss", "sai_task", "keo_nham")],
        "bo_hit_do_moc_thoi_gian": [r for r in rows if r["bo_hit_do_moc_thoi_gian"]],
        "rows": rows,
    }
    res = Path(__file__).parent / "results" / f"no_llm_seedcache_{datetime.now():%Y%m%d_%H%M%S}.json"
    res.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("tong", "dev", "test", "theo_nhom")}, ensure_ascii=False, indent=2))
    for r in out["loi"]:
        print(f'{r["outcome"]:9} {r["gold"]:26} -> {r["pred"]:26} {r["score"]}  {r["text"]}')
    print("Bỏ HIT do mốc thời gian:", [(r["text"], r["raw_hit"], r["outcome"]) for r in out["bo_hit_do_moc_thoi_gian"]])
    print("Kết quả:", res)


if __name__ == "__main__":
    main()
