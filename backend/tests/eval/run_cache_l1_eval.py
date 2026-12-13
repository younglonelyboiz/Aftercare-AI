"""Đo đường trúng L1 sau khi đưa L1 lên trước bước phân loại (node l1_lookup).

Cần Redis tạm, ví dụ: docker run -d --rm --name l1-eval -p 6390:6379 redis:7-alpine
Mỗi seed FAQ chạy 2 lượt trên đồ thị thật (DB test, cache bật, L1 Redis + L2 pgvector):
  1. câu chuẩn khi cache trống -> chạy đủ RAG + LLM + Output Guard, ghi L1 và L2 nếu qua Guard;
  2. hỏi lại y hệt -> phải trúng L1 ở l1_lookup, không gọi LLM nào.
AN TOÀN: chỉ chạy trên DB `aftercare_rebuild_test`; xoá query_cache_entries và Redis tạm lúc bắt đầu.
Chạy:  cd backend && REDIS_URL=redis://localhost:6390/0 ../venv/bin/python -m tests.eval.run_cache_l1_eval
"""
from __future__ import annotations

import json
import os
import statistics
import time
from datetime import datetime
from pathlib import Path

os.environ["REBUILD_POSTGRES_DB"] = "aftercare_rebuild_test"
os.environ.pop("DATABASE_URL", None)
os.environ["CACHE_ENABLED"] = "true"
assert os.environ.get("REDIS_URL"), "cần REDIS_URL trỏ tới Redis tạm"

from sqlalchemy import text  # noqa: E402

from tests.eval.run_e2e_chat_eval import DOT_MAI, PATIENT_MAI, USER_MAI, UsageCollector, _price, branch_of, pct  # noqa: E402
from src.core.db import get_session_factory  # noqa: E402
from src.core.security import AuthContext  # noqa: E402
from src.modules.assistant.factory import build_orchestrator  # noqa: E402
from src.modules.assistant.llm import tracer as tracer_mod  # noqa: E402
from src.modules.assistant.schemas import ChatTurn  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
DATA = REPO / "Data/cache_benchmark_v2"
OUT_DIR = Path(__file__).resolve().parent / "results"


def main() -> None:
    import redis
    redis.Redis.from_url(os.environ["REDIS_URL"]).flushdb()
    seeds = [json.loads(l) for l in (DATA / "seed_pool.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    with get_session_factory()() as db:
        assert db.execute(text("select current_database()")).scalar() == "aftercare_rebuild_test"
        db.execute(text("delete from query_cache_entries")); db.commit()

    collector = UsageCollector()
    base = tracer_mod.Tracer.callbacks
    tracer_mod.Tracer.callbacks = lambda self: [*base(self), collector]
    orch = build_orchestrator()
    deps, graph = orch._deps, orch._graph
    ctx = AuthContext(user_id=USER_MAI, role="benh_nhan", patient_id=PATIENT_MAI, ma_dot=DOT_MAI)
    graph.invoke({"ctx": ctx, "turn": ChatTurn(None, "Hen là gì?"), "started_at": time.perf_counter(),
                  "events": [], "user_message_id": None})  # khởi động, không tính

    def run(q: str) -> dict:
        collector.calls.clear()
        turn = ChatTurn(None, q)
        started = time.perf_counter()
        msg_id = deps.store.save_user_message(ctx, turn) if deps.store is not None else None
        nodes, layer, lookup_ms = [], None, None
        t_prev = started
        for upd in graph.stream({"ctx": ctx, "turn": turn, "started_at": started, "events": [],
                                 "user_message_id": msg_id},
                                config={"callbacks": tracer_mod.default_tracer.callbacks()}, stream_mode="updates"):
            now = time.perf_counter()
            for node, val in upd.items():
                nodes.append(node)
                if node in ("l1_lookup", "query_cache_lookup") and isinstance(val, dict) and val.get("cache_hit"):
                    layer, lookup_ms = val["cache_layer"].value, round((now - t_prev) * 1000, 1)
            t_prev = now
        cost = sum(x["in"] / 1e6 * p[0] + x["out"] / 1e6 * p[1] for x in collector.calls if (p := _price(x["model"])))
        return {"query": q, "branch": branch_of(nodes), "nodes": nodes, "cache_layer": layer,
                "lookup_ms": lookup_ms, "latency_ms": round((time.perf_counter() - started) * 1000),
                "llm_calls": len(collector.calls), "cost_usd": round(cost, 6)}

    rows = []
    for sd in seeds:
        first = run(sd["canonical_query"])
        if first["branch"] != "answer":
            print(sd["seed_id"], "không qua Guard, không được cache"); continue
        rep = run(sd["canonical_query"])
        rows.append({"seed_id": sd["seed_id"], "query": sd["canonical_query"], "first": first, "repeat": rep})
        print(f"{sd['seed_id']} lần đầu {first['latency_ms']:6}ms | lặp lại {rep['cache_layer']} "
              f"{rep['latency_ms']:5}ms, {rep['llm_calls']} lời gọi LLM, ${rep['cost_usd']:.5f}")
    tracer_mod.default_tracer.flush()

    rep = [r["repeat"] for r in rows]
    hits = [x for x in rep if x["cache_layer"] == "L1"]
    lat = [x["latency_ms"] for x in hits]
    summary = {"seeds_cached": len(rows), "l1_hits": len(hits),
               "l1_hits_at_l1_lookup": sum(1 for x in hits if x["nodes"][0] == "l1_lookup" and "classify_input" not in x["nodes"]),
               "llm_calls_total": sum(x["llm_calls"] for x in hits),
               "latency_ms": {"p50": pct(lat, .5), "p95": pct(lat, .95), "mean": round(statistics.mean(lat)) if lat else 0},
               "lookup_ms_p50": pct([x["lookup_ms"] for x in hits], .5),
               "cost_usd_total": round(sum(x["cost_usd"] for x in hits), 6)}
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"cache_l1_first_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"time": datetime.now().isoformat(timespec="seconds"), "summary": summary, "rows": rows},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
