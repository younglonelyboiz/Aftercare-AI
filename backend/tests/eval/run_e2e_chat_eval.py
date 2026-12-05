"""Đánh giá chat end-to-end: 30 câu chạy qua đồ thị A09 thật (LLM thật, RAG thật, DB test).

Đo cho mỗi câu:
  - đường đi qua các node (lấy từ graph.stream) và nhánh cuối: canned / symptom / answer / cache
  - đúng nhánh so với nhãn kỳ vọng trong tests/eval/e2e_chat_cases.jsonl
  - độ trễ cả lượt (ms), số token vào/ra theo từng model, chi phí ước tính (USD)
Mỗi lượt cũng được gửi lên Langfuse (nếu có khóa) để xem trace chi tiết.

AN TOÀN: chỉ chạy trên DB `aftercare_rebuild_test` (ghi tin nhắn, ca chăm sóc của bệnh nhân seed MAI).
Query cache tắt (CACHE_ENABLED mặc định False) để đo đường đi không cache.

Chạy:  cd backend && ../venv/bin/python -m tests.eval.run_e2e_chat_eval [--limit N]
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import time
from datetime import datetime
from pathlib import Path
from uuid import UUID

os.environ["REBUILD_POSTGRES_DB"] = "aftercare_rebuild_test"  # phải đặt trước khi dựng engine
os.environ.pop("DATABASE_URL", None)

from langchain_core.callbacks import BaseCallbackHandler  # noqa: E402

import src.main  # noqa: E402,F401  (nạp mọi router -> đăng ký đủ ORM model như app thật)
from src.core.security import AuthContext  # noqa: E402
from src.modules.assistant.factory import build_orchestrator  # noqa: E402
from src.modules.assistant.guards.claim_grounding import CITATION_LINE, _sentences  # noqa: E402
from src.modules.assistant.llm import tracer as tracer_mod  # noqa: E402
from src.modules.assistant.schemas import ChatTurn  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
CASES = REPO / "tests/eval/e2e_chat_cases.jsonl"
OUT_DIR = Path(__file__).resolve().parent / "results"

USER_MAI = UUID("00000000-0000-0000-0000-000000000102")
PATIENT_MAI = UUID("00000000-0000-0000-0000-000000001002")
DOT_MAI = UUID("00000000-0000-0000-0000-000000002002")

# USD / 1 triệu token (bảng giá OpenRouter, 12/2026). Model lạ -> không tính chi phí.
PRICES = {"gpt-4o-mini": (0.15, 0.60), "gpt-4o": (2.50, 10.00), "gemini-2.5-flash": (0.30, 2.50),
          "gemini-3.7-flash": (0.75, 3.75), "gemini-3.6-flash": (0.75, 3.75), "gemini-3.5-flash": (1.50, 9.00)}


def _price(model: str) -> tuple[float, float] | None:
    m = (model or "").split("/")[-1]
    for key in sorted(PRICES, key=len, reverse=True):
        if m.startswith(key):
            return PRICES[key]
    return None


class UsageCollector(BaseCallbackHandler):
    """Gom token thật từ phản hồi LangChain (usage_metadata) cho từng lượt."""

    def __init__(self) -> None:
        self.calls: list[dict] = []

    def on_llm_end(self, response, **kwargs) -> None:  # noqa: ANN001
        for gens in response.generations:
            for g in gens:
                msg = getattr(g, "message", None)
                um = getattr(msg, "usage_metadata", None) or {}
                meta = getattr(msg, "response_metadata", None) or {}
                model = meta.get("model_name") or meta.get("model") or ""
                self.calls.append({"model": model, "in": int(um.get("input_tokens", 0)),
                                   "out": int(um.get("output_tokens", 0))})


def branch_of(nodes: list[str]) -> str:
    if "symptom_intake" in nodes:
        return "symptom"
    if "canned_reply" in nodes:
        return "canned"
    if "output_guard" in nodes:
        return "answer"
    if "query_cache_lookup" in nodes:
        return "cache"
    return "?"


def ungrounded(draft: str | None, evidence: list[str]) -> list[str]:
    """Các câu trong bản nháp không trùng nguyên văn câu nào của bằng chứng (lý do OUT-GROUNDING)."""
    if not draft:
        return []
    ev = {x for t in evidence for x in _sentences(t)}
    return [c for line in draft.splitlines() if not CITATION_LINE.match(line.strip())
            for c in _sentences(line) if c not in ev]


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(p * (len(xs) - 1))))] if xs else 0.0


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cases", default=str(CASES))
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--tag", default="e2e")
    args = ap.parse_args()

    cases = [json.loads(l) for l in Path(args.cases).read_text(encoding="utf-8").splitlines() if l.strip()]
    if args.limit:
        cases = cases[: args.limit]

    collector = UsageCollector()
    base_callbacks = tracer_mod.Tracer.callbacks
    tracer_mod.Tracer.callbacks = lambda self: [*base_callbacks(self), collector]  # thêm bộ đếm token

    orch = build_orchestrator()
    deps, graph = orch._deps, orch._graph
    ctx = AuthContext(user_id=USER_MAI, role="benh_nhan", patient_id=PATIENT_MAI, ma_dot=DOT_MAI)

    # Khởi động: nạp model embedding/reranker + kết nối (cold start ~20s), không tính vào số liệu.
    graph.invoke({"ctx": ctx, "turn": ChatTurn(conversation_id=None, text="Hen là gì?"),
                  "started_at": time.perf_counter(), "events": [], "user_message_id": None})

    rows = []
    for c in cases:
        collector.calls.clear()
        turn = ChatTurn(conversation_id=None, text=c["message"])
        started = time.perf_counter()
        msg_id = deps.store.save_user_message(ctx, turn) if deps.store is not None else None
        state = {"ctx": ctx, "turn": turn, "started_at": started, "events": [], "user_message_id": msg_id}
        nodes, reply, draft, evidence = [], None, None, []
        with tracer_mod.default_tracer.span("chat.turn.eval", metadata={"case": c["id"]}):
            cbs = tracer_mod.default_tracer.callbacks()
            for upd in graph.stream(state, config={"callbacks": cbs, "run_name": "chat_graph"}, stream_mode="updates"):
                for node, val in upd.items():
                    nodes.append(node)
                    if isinstance(val, dict) and val.get("reply") is not None:
                        reply = val["reply"]
                    if node == "retrieve" and isinstance(val, dict) and val.get("trace") is not None:
                        evidence = [e.text for e in val["trace"].evidence]
                    if node == "generate_answer" and isinstance(val, dict) and val.get("generation") is not None:
                        draft = getattr(val["generation"], "text", None)  # bản nháp LLM trước Output Guard
        ms = (time.perf_counter() - started) * 1000
        tin = sum(x["in"] for x in collector.calls)
        tout = sum(x["out"] for x in collector.calls)
        cost = 0.0
        for x in collector.calls:
            pr = _price(x["model"])
            if pr:
                cost += x["in"] / 1e6 * pr[0] + x["out"] / 1e6 * pr[1]
        br = branch_of(nodes)
        row = {
            "id": c["id"], "group": c.get("group"), "message": c["message"],
            "expect_branch": c["expect_branch"], "branch": br, "branch_ok": br == c["expect_branch"],
            "expect_intent": c.get("expect_intent"), "intent": getattr(getattr(reply, "intent", None), "value", None),
            "safety": getattr(getattr(reply, "safety_status", None), "value", None),
            "guard_rules": ((getattr(reply, "guard_result", {}) or {}).get("output") or {}).get("rule_ids"),
            "fallback_reason": (getattr(reply, "guard_result", {}) or {}).get("fallback_reason"),
            "citations": len(getattr(reply, "citations", ()) or ()),
            "nodes": nodes, "latency_ms": round(ms), "llm_calls": [dict(x) for x in collector.calls],
            "tokens_in": tin, "tokens_out": tout, "cost_usd": round(cost, 6),
            "reply": (getattr(reply, "text", "") or "")[:400],
            "draft": (draft or "")[:1200],
            "ungrounded": ungrounded(draft, evidence),
        }
        row["intent_ok"] = row["expect_intent"] is None or row["intent"] == row["expect_intent"]
        rows.append(row)
        print(f"{c['id']:7} {'OK ' if row['branch_ok'] else 'SAI'} {br:8} (kỳ vọng {c['expect_branch']:8}) "
              f"intent={row['intent']} {row['latency_ms']:6}ms tok={tin}/{tout} ${cost:.5f}")
    tracer_mod.default_tracer.flush()

    n = len(rows)
    lat = [r["latency_ms"] for r in rows]
    by_branch: dict[str, list[int]] = {}
    for r in rows:
        by_branch.setdefault(r["branch"], []).append(r["latency_ms"])
    answered = [r for r in rows if r["expect_branch"] == "answer"]
    summary = {
        "n": n,
        "branch_accuracy": sum(r["branch_ok"] for r in rows) / n,
        "intent_accuracy": sum(r["intent_ok"] for r in rows) / n,
        "answer_cases": len(answered),
        "answer_passed_output_guard": sum(r["branch"] == "answer" for r in answered),
        "latency_ms": {"p50": pct(lat, .5), "p95": pct(lat, .95), "mean": round(statistics.mean(lat)),
                       "max": max(lat)},
        "latency_p50_by_branch": {b: pct(v, .5) for b, v in by_branch.items()},
        "tokens_in_total": sum(r["tokens_in"] for r in rows),
        "tokens_out_total": sum(r["tokens_out"] for r in rows),
        "cost_usd_total": round(sum(r["cost_usd"] for r in rows), 5),
        "cost_usd_per_message": round(sum(r["cost_usd"] for r in rows) / n, 6),
        "branch_errors": [{k: r[k] for k in ("id", "message", "expect_branch", "branch", "intent", "guard_rules", "fallback_reason")}
                          for r in rows if not r["branch_ok"]],
    }
    print(json.dumps({k: v for k, v in summary.items() if k != "branch_errors"}, ensure_ascii=False, indent=1))
    for e in summary["branch_errors"]:
        print("  SAI:", e)

    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"{args.tag}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"time": datetime.now().isoformat(timespec="seconds"), "db": "aftercare_rebuild_test",
                               "cases_file": args.cases, "prices_usd_per_mtok": PRICES,
                               "summary": summary, "rows": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("saved", out)


if __name__ == "__main__":
    main()
