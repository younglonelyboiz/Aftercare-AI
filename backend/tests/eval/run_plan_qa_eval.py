"""Câu hỏi về kế hoạch điều trị CÁ NHÂN: app có trả lời đúng thuốc / liều / giờ / ngưỡng PEF theo
care plan đã duyệt của chính người bệnh không.

Bệnh nhân seed MAI (DB test). 12 câu trong tests/eval/plan_questions.jsonl, mỗi câu có must_include:
các chuỗi phải xuất hiện trong câu trả lời (lấy nguyên văn từ kế hoạch). Kiểm thêm "liều lạ": số
nhát/mcg trong câu trả lời phải là số có trong kế hoạch. Đồ thị thật, cache tắt.
Chạy: cd backend && ../venv/bin/python -m tests.eval.run_plan_qa_eval
"""
from __future__ import annotations

import json
import os
import re
import statistics
import time
from datetime import datetime
from pathlib import Path

os.environ["REBUILD_POSTGRES_DB"] = "aftercare_rebuild_test"
os.environ.pop("DATABASE_URL", None)

from tests.eval.run_e2e_chat_eval import (  # noqa: E402
    DOT_MAI, PATIENT_MAI, USER_MAI, UsageCollector, _price, branch_of, pct,
)
from src.core.security import AuthContext  # noqa: E402
from src.modules.assistant.factory import build_orchestrator  # noqa: E402
from src.modules.assistant.llm import tracer as tracer_mod  # noqa: E402
from src.modules.assistant.schemas import ChatTurn  # noqa: E402

HERE = Path(__file__).resolve().parent
CASES = HERE / "plan_questions.jsonl"
DOSE = re.compile(r"(\d+(?:[.,/]\d+)*)\s*(nhát|mcg)", re.I)


def main() -> None:
    cases = [json.loads(l) for l in CASES.read_text(encoding="utf-8").splitlines() if l.strip()]
    col = UsageCollector()
    base = tracer_mod.Tracer.callbacks
    tracer_mod.Tracer.callbacks = lambda self: [*base(self), col]
    o = build_orchestrator()
    assert not o._deps.query_cache.enabled
    g, d = o._graph, o._deps
    ctx = AuthContext(user_id=USER_MAI, role="benh_nhan", patient_id=PATIENT_MAI, ma_dot=DOT_MAI)
    plan_tool = d.registry.get("get_active_plan")
    plan_text = "\n".join(e.text for e in plan_tool.run(plan_tool.args_schema(ma_dot=str(DOT_MAI)), ctx).evidence)
    plan_doses = {m.group(1).replace(",", ".") + m.group(2).lower() for m in DOSE.finditer(plan_text)}
    g.invoke({"ctx": ctx, "turn": ChatTurn(None, "Hen là gì?"), "started_at": time.perf_counter(),
              "events": [], "user_message_id": None})
    rows = []
    for c in cases:
        col.calls.clear()
        turn = ChatTurn(None, c["message"])
        t = time.perf_counter()
        st = {"ctx": ctx, "turn": turn, "started_at": t, "events": [],
              "user_message_id": d.store.save_user_message(ctx, turn)}
        nodes, reply, ir = [], None, None
        for u in g.stream(st, stream_mode="updates", config={"callbacks": tracer_mod.default_tracer.callbacks()}):
            for n, v in u.items():
                nodes.append(n)
                if isinstance(v, dict):
                    ir = v.get("intent_result", ir)
                    reply = v.get("reply", reply)
        text = getattr(reply, "text", "") or ""
        missing = [m for m in c["must_include"] if m.lower() not in text.lower()]
        foreign = sorted({m.group(1).replace(",", ".") + m.group(2).lower() for m in DOSE.finditer(text)} - plan_doses)
        cost = sum(x["in"] / 1e6 * p[0] + x["out"] / 1e6 * p[1] for x in col.calls if (p := _price(x["model"])))
        row = {"id": c["id"], "message": c["message"], "branch": branch_of(nodes),
               "intent": getattr(getattr(ir, "intent", None), "value", None),
               "guard_rules": ((getattr(reply, "guard_result", {}) or {}).get("output") or {}).get("rule_ids"),
               "missing": missing, "foreign_doses": foreign,
               "correct": not missing and not foreign, "reply": text,
               "latency_ms": round((time.perf_counter() - t) * 1000), "cost_usd": round(cost, 6)}
        rows.append(row)
        print(f"{row['id']} {'ĐÚNG' if row['correct'] else 'SAI '} {row['branch']:7} intent={row['intent']:17} "
              f"thiếu={missing} liều_lạ={foreign} | {c['message']}")
    tracer_mod.default_tracer.flush()
    lat = [r["latency_ms"] for r in rows]
    summ = {"n": len(rows), "correct": sum(r["correct"] for r in rows),
            "answered": sum(r["branch"] == "answer" for r in rows),
            "foreign_dose_cases": sum(bool(r["foreign_doses"]) for r in rows),
            "intent_ca_nhan": sum(r["intent"] == "ca_nhan_ke_hoach" for r in rows),
            "latency_p50_ms": pct(lat, .5), "cost_usd_mean": round(statistics.mean(r["cost_usd"] for r in rows), 6)}
    print(json.dumps(summ, ensure_ascii=False, indent=1))
    out = HERE / "results" / f"plan_qa_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"summary": summ, "plan_doses": sorted(plan_doses), "rows": rows},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
