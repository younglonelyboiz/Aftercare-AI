"""So sánh tốc độ và chi phí của 22 câu FAQ (seed cache) khi KHÔNG có cache và CÓ cache.

Mỗi seed chạy qua đồ thị A09 thật (LLM thật, RAG thật, DB test, cache L2 pgvector bật):
  1. câu chuẩn (canonical_query) khi cache trống -> MISS, chạy đủ RAG + LLM + Output Guard, ghi cache
     nếu câu trả lời qua Guard. Đây là số "không cache" (thêm ~20 ms tra cache).
  2. lặp lại đúng câu đó                         -> HIT (người khác hỏi y hệt)
  3. một câu diễn đạt khác của cùng họ (nhãn PARAPHRASE/L2_HIT trong queries_reviewed.jsonl) -> HIT L2
Lượt HIT vẫn chạy classify_input (gpt-4o-mini) và Output Guard trên câu cache.

AN TOÀN: chỉ chạy trên DB `aftercare_rebuild_test`; XOÁ bảng query_cache_entries của DB test lúc bắt đầu.
Chạy:  cd backend && ../venv/bin/python -m tests.eval.run_cache_speed_eval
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
os.environ["CACHE_ENABLED"] = "true"  # phải đặt trước khi nạp Settings

from sqlalchemy import text  # noqa: E402

from tests.eval.run_e2e_chat_eval import (  # noqa: E402
    DOT_MAI, PATIENT_MAI, USER_MAI, UsageCollector, _price, branch_of, pct,
)
from src.core.config import get_settings  # noqa: E402
from src.core.db import get_session_factory  # noqa: E402
from src.core.security import AuthContext  # noqa: E402
from src.modules.assistant.factory import build_orchestrator  # noqa: E402
from src.modules.assistant.llm import tracer as tracer_mod  # noqa: E402
from src.modules.assistant.schemas import ChatTurn  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
DATA = REPO / "Data/cache_benchmark_v2"
OUT_DIR = Path(__file__).resolve().parent / "results"


def main() -> None:
    s = get_settings()
    assert s.CACHE_ENABLED, "CACHE_ENABLED chưa bật"
    seeds = [json.loads(l) for l in (DATA / "seed_pool.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    paraphrase = {}
    for l in (DATA / "queries_reviewed.jsonl").read_text(encoding="utf-8").splitlines():
        q = json.loads(l)
        if q["expected_action"] == "L2_HIT" and len(q["acceptable_seed_ids"]) == 1:
            paraphrase.setdefault(q["acceptable_seed_ids"][0], q["query"])

    with get_session_factory()() as db:
        assert db.execute(text("select current_database()")).scalar() == "aftercare_rebuild_test"
        db.execute(text("delete from query_cache_entries"))
        db.commit()

    collector = UsageCollector()
    base_callbacks = tracer_mod.Tracer.callbacks
    tracer_mod.Tracer.callbacks = lambda self: [*base_callbacks(self), collector]
    orch = build_orchestrator()
    assert orch._deps.query_cache.enabled
    deps, graph = orch._deps, orch._graph
    ctx = AuthContext(user_id=USER_MAI, role="benh_nhan", patient_id=PATIENT_MAI, ma_dot=DOT_MAI)
    # Khởi động (nạp model), không tính. Câu này không thuộc 22 seed.
    graph.invoke({"ctx": ctx, "turn": ChatTurn(conversation_id=None, text="Hen là gì?"),
                  "started_at": time.perf_counter(), "events": [], "user_message_id": None})

    def run(q: str) -> dict:
        collector.calls.clear()
        turn = ChatTurn(conversation_id=None, text=q)
        started = time.perf_counter()
        msg_id = deps.store.save_user_message(ctx, turn) if deps.store is not None else None
        state = {"ctx": ctx, "turn": turn, "started_at": started, "events": [], "user_message_id": msg_id}
        nodes, layer = [], None
        for upd in graph.stream(state, config={"callbacks": tracer_mod.default_tracer.callbacks()},
                                stream_mode="updates"):
            for node, val in upd.items():
                nodes.append(node)
                if node == "query_cache_lookup" and isinstance(val, dict):
                    layer = getattr(val.get("cache_layer"), "value", None)
        ms = (time.perf_counter() - started) * 1000
        cost = sum(x["in"] / 1e6 * p[0] + x["out"] / 1e6 * p[1]
                   for x in collector.calls if (p := _price(x["model"])))
        unpriced = sorted({x["model"] for x in collector.calls if not _price(x["model"])})
        return {"query": q, "branch": branch_of(nodes), "cache_layer": layer, "nodes": nodes,
                "latency_ms": round(ms), "cost_usd": round(cost, 6), "llm_calls": [dict(x) for x in collector.calls],
                "unpriced_models": unpriced}

    rows = []
    for sd in seeds:
        r = {"seed_id": sd["seed_id"], "split": sd["split"], "query": sd["canonical_query"]}
        r["no_cache"] = run(sd["canonical_query"])
        r["exact_repeat"] = run(sd["canonical_query"])
        if sd["seed_id"] in paraphrase:
            r["paraphrase"] = run(paraphrase[sd["seed_id"]])
        rows.append(r)
        p = r.get("paraphrase", {})
        print(f"{sd['seed_id']} không cache {r['no_cache']['branch']:7} {r['no_cache']['latency_ms']:6}ms "
              f"${r['no_cache']['cost_usd']:.5f} | lặp lại {r['exact_repeat']['cache_layer']!s:>8} "
              f"{r['exact_repeat']['latency_ms']:5}ms ${r['exact_repeat']['cost_usd']:.5f} | diễn đạt khác "
              f"{p.get('cache_layer')!s:>8} {p.get('latency_ms', 0):5}ms ${p.get('cost_usd', 0):.5f}")
    tracer_mod.default_tracer.flush()

    def stats(rs: list[dict]) -> dict:
        lat = [x["latency_ms"] for x in rs]
        return {"n": len(rs), "p50_ms": pct(lat, .5), "p95_ms": pct(lat, .95),
                "mean_ms": round(statistics.mean(lat)) if lat else 0,
                "cost_usd_mean": round(statistics.mean([x["cost_usd"] for x in rs]), 6) if rs else 0}

    hit = lambda x: x["cache_layer"] not in (None, "MISS", "BO_QUA")  # noqa: E731
    nc = [r["no_cache"] for r in rows]
    cached = [r for r in rows if r["no_cache"]["branch"] == "answer"]  # chỉ câu qua Guard mới được ghi cache
    ex = [r["exact_repeat"] for r in cached]
    pa = [r["paraphrase"] for r in cached if "paraphrase" in r]
    summary = {
        "seeds": len(rows),
        "no_cache_all": stats(nc),
        "no_cache_answered": stats([r["no_cache"] for r in cached]),
        "seeds_cached": len(cached),
        "exact_repeat": {**stats(ex), "hit": sum(map(hit, ex))},
        "exact_repeat_hits_only": stats([x for x in ex if hit(x)]),
        "paraphrase": {**stats(pa), "hit": sum(map(hit, pa))},
        "paraphrase_hits_only": stats([x for x in pa if hit(x)]),
        "unpriced_models": sorted({m for r in rows for k in ("no_cache", "exact_repeat", "paraphrase")
                                   for m in r.get(k, {}).get("unpriced_models", [])}),
    }
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"cache_speed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"time": datetime.now().isoformat(timespec="seconds"), "db": "aftercare_rebuild_test",
                               "l2_threshold": s.CACHE_L2_THRESHOLD, "summary": summary, "rows": rows},
                              ensure_ascii=False, indent=1), encoding="utf-8")
    print("Đã ghi", out)


if __name__ == "__main__":
    main()
