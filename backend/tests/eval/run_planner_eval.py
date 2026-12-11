"""Đo planner (phần agent): câu cá nhân ngoài danh sách -> LLM chọn tool chỉ-đọc. GỌI LLM THẬT (tốn phí).

Đo 2 lớp:
- raw: JSON LLM trả về (Planner._llm_steps), chưa qua lưới an toàn.
- final: kế hoạch thật sẽ chạy trong web = Planner.plan (LLM rỗng/lỗi -> rule_plan) + lọc allowlist / trùng / tối đa
  3 bước như node plan_tools.
Chấm: tập tool == gold hoặc thuộc chap_nhan_them -> "dung"; thiếu tool gold -> "thieu"; thừa -> "thua".
Ngày: case có `ngay` -> args.ngay của get_medication_logs phải đúng ngày đó (hôm nay cố định 2026-12-11).

Dữ liệu: Data/planner_eval/cases.jsonl (tổng hợp, AI gán nhãn, chưa người duyệt).
Chạy: cd backend && python -m tests.eval.run_planner_eval [--repeat 1]
"""
from __future__ import annotations

import argparse
import json
import time
import uuid
from collections import Counter
from datetime import datetime
from pathlib import Path

from src.core.security import AuthContext
from src.modules.assistant.executors.registry import executor_tools
from src.modules.assistant.llm.gateway import LLMGateway
from src.modules.assistant.orchestrator.nodes import READ_ONLY_TOOLS
from src.modules.assistant.planning.planner import MAX_STEPS, Planner
from src.modules.assistant.schemas import Intent

ROOT = Path(__file__).resolve().parents[3]
TODAY = "2026-12-11"


def load():
    rows = [json.loads(l) for l in (ROOT / "Data/planner_eval/cases.jsonl").read_text(encoding="utf-8").splitlines()
            if l.strip()]
    return [r for r in rows if "_meta" not in r]


def final_steps(steps):
    out, seen = [], set()
    for st in steps:
        if st.tool not in READ_ONLY_TOOLS or st.tool in seen or len(out) >= MAX_STEPS:
            continue
        seen.add(st.tool)
        out.append(st)
    return out


def grade(tools: set[str], case) -> str:
    gold = set(case["gold"])
    if tools == gold or any(tools == set(a) for a in case["chap_nhan_them"]):
        return "dung"
    if not gold <= tools:
        return "thieu"
    return "thua"


def date_ok(steps, case):
    if not case.get("ngay"):
        return None
    for st in steps:
        if st.tool == "get_medication_logs":
            return str(st.args.get("ngay") or "") == case["ngay"]
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repeat", type=int, default=1)
    args = ap.parse_args()
    gw = LLMGateway()
    planner = Planner(gw)
    specs = executor_tools().specs()
    ctx = AuthContext(user_id=uuid.uuid4(), role="benh_nhan", patient_id=uuid.uuid4(), ma_dot=uuid.uuid4())
    rows = []
    for rep in range(args.repeat):
        for c in load():
            t0 = time.perf_counter()
            err = None
            try:
                raw = list(planner._llm_steps(c["text"], Intent.CA_NHAN_KE_HOACH, ctx, specs, TODAY))
            except Exception as e:  # LLM lỗi / JSON hỏng
                raw, err = [], f"{type(e).__name__}: {e}"[:200]
            ms = round((time.perf_counter() - t0) * 1000)
            # final: như Planner.plan -> rule_plan khi raw rỗng/lỗi, rồi lọc như node plan_tools
            if raw:
                fin = final_steps(raw)
                src = "PLANNER"
            elif err is None and planner.last_raw_empty:  # LLM chủ động trả rỗng -> canned_reply + menu
                fin, src = [], "PLANNER_RONG"
            else:
                from src.modules.assistant.planning.planner import rule_plan
                fin = final_steps(rule_plan(c["text"], Intent.CA_NHAN_KE_HOACH, ctx, specs).steps)
                src = "RULE"
            raw_tools = {s.tool for s in raw}
            fin_tools = {s.tool for s in fin}
            rows.append({**c, "rep": rep, "ms": ms, "loi": err,
                         "raw": [{"tool": s.tool, "args": {k: str(v) for k, v in s.args.items()}} for s in raw],
                         "raw_ngoai_allowlist": sorted(raw_tools - set(READ_ONLY_TOOLS)),
                         "raw_cham": grade(raw_tools & set(READ_ONLY_TOOLS), c), "raw_ngay_dung": date_ok(raw, c),
                         "final_source": src, "final": sorted(fin_tools), "final_cham": grade(fin_tools, c)})
            print(f'{c["id"]:7} raw={sorted(raw_tools)!s:60} {rows[-1]["raw_cham"]:5} final={rows[-1]["final_cham"]:5} '
                  f'{ms}ms {err or ""}', flush=True)

    def summ(rs, key):
        return dict(Counter(r[key] for r in rs))

    errs = [r for r in rows if r["loi"]]
    rows_all, rows = rows, [r for r in rows if not r["loi"]]  # chấm trên câu LLM trả lời được

    dates = [r["raw_ngay_dung"] for r in rows if r["raw_ngay_dung"] is not None]
    gold_empty = [r for r in rows if not r["gold"]]
    gold_tool = [r for r in rows if r["gold"]]
    ms = sorted(r["ms"] for r in rows)
    out = {
        "ghi_chu": "Dữ liệu tổng hợp do AI viết và gán nhãn, chưa người duyệt. Gọi LLM thật.",
        "model": gw._env("OPENROUTER_MODEL", "openai/gpt-4o"), "today": TODAY, "n": len(rows_all), "repeat": args.repeat,
        "raw": summ(rows, "raw_cham"), "final": summ(rows, "final_cham"),
        "raw_theo_split": {s: summ([r for r in rows if r["split"] == s], "raw_cham") for s in ("dev", "test")},
        "raw_gold_co_tool": summ(gold_tool, "raw_cham"), "raw_gold_rong": summ(gold_empty, "raw_cham"),
        "final_gold_rong": summ(gold_empty, "final_cham"),
        "ngay_dung": f"{sum(dates)}/{len(dates)}",
        "raw_chon_tool_ngoai_allowlist": sum(1 for r in rows if r["raw_ngoai_allowlist"]),
        "llm_loi": len(errs), "llm_loi_ids": [r["id"] for r in errs], "n_cham": len(rows),
        "ms_p50": ms[len(ms) // 2], "ms_p95": ms[int(len(ms) * 0.95) - 1],
        "rows": rows_all,
    }
    res = Path(__file__).parent / "results" / f"planner_{datetime.now():%Y%m%d_%H%M%S}.json"
    res.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in out.items() if k != "rows"}, ensure_ascii=False, indent=2))
    print("Kết quả:", res)


if __name__ == "__main__":
    main()
