"""Parity: so quyết định định tuyến của PgSemanticCache (đã port) với Engine B1 tuned của benchmark.

Dùng CÙNG embedding (bge-m3 chạy bằng benchmarks.cache.models.LocalModels) cho cả hai phía.
Dữ liệu: Data/cache_benchmark_v2 (seed_pool.jsonl + queries_reviewed.jsonl), bỏ nhóm EXACT như runner.
Ngưỡng: lock.json -> selected.B1.cosine (0.82). CHỈ ghi vào DB aftercare_rebuild_test (bảng query_cache_entries).

Chạy:  cd backend && REBUILD_POSTGRES_DB=aftercare_rebuild_test ../venv/bin/python tests/eval/run_cache_parity.py
Chỉ đọc benchmarks/, Data/, reports/.
"""
from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ["REBUILD_POSTGRES_DB"] = "aftercare_rebuild_test"
os.environ.pop("DATABASE_URL", None)

BACKEND = Path(__file__).resolve().parents[2]
ROOT = BACKEND.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(BACKEND))

LOCK = ROOT / "benchmarks/cache/results/2026-12-01-dev-gpu-v5-whitelist-guard/dev/lock.json"


def main() -> int:
    from benchmarks.cache.data import load_dataset, read_json
    from benchmarks.cache.engine import Engine, Thresholds
    from benchmarks.cache.models import LocalModels

    from sqlalchemy import delete, text
    from src.core.db import get_engine, get_session_factory
    from src.modules.cache.models import QueryCacheEntry
    from src.modules.cache.l2_pgvector import PgSemanticCache
    from src.modules.cache.schemas import NormalizedQuery

    assert get_engine().url.database == "aftercare_rebuild_test"
    config = read_json(ROOT / "benchmarks/cache/config.json")
    lock = read_json(LOCK)
    th = Thresholds(**lock["selected"]["B1"])
    pool, queries = load_dataset(str(ROOT / "Data/cache_benchmark_v2/seed_pool.jsonl"),
                                 str(ROOT / "Data/cache_benchmark_v2/queries_reviewed.jsonl"))
    queries = [q for q in queries if q["group"] != "EXACT"]

    models = LocalModels(config, need_nli=False)
    engine = Engine(pool["seeds"], models, config)

    texts = (
        [q["query"] for q in queries]
        + [s["query"] for s in pool["seeds"]]
        + config["whitelist"]["positive_examples"]
        + config["whitelist"]["negative_examples"]
    )
    texts = list(dict.fromkeys(texts))
    table = dict(zip(texts, models.embed(texts)))

    sf = get_session_factory()
    with sf() as s:
        s.execute(delete(QueryCacheEntry))
        exp = datetime.now(timezone.utc) + timedelta(days=1)
        for seed, vec in zip(pool["seeds"], engine.seed_vectors):
            s.add(QueryCacheEntry(
                ma=uuid.uuid4(), khoa_exact="seed-" + seed["seed_id"], cau_hoi_chuan_hoa=seed["query"],
                embedding=vec, intent="x", ngon_ngu="vi", cau_tra_loi=seed["seed_id"],
                source_snapshot={"seed_id": seed["seed_id"]}, versions={}, het_han_luc=exp))
        s.commit()

    cache = PgSemanticCache(
        session_factory=sf, embed=lambda t: table[t], threshold=th.cosine,
        token_count=models.token_count, rules={"whitelist": config["whitelist"], "guard": config["guard"]},
    )

    agree = 0
    diffs = []
    per_split: dict[str, list[int]] = {}
    hits = 0
    for q in queries:
        bench = engine.decide(q["query"], "B1", th)
        bench_route = ("HIT", bench["seed_id"]) if bench["action"] == "HIT" else ("NOHIT", None)
        nq = NormalizedQuery(text=q["query"], query_hash="h", intent="x", raw_text=q["query"])
        cand = cache.get(nq)
        port_route = ("HIT", cand.response) if cand else ("NOHIT", None)
        ok = bench_route == port_route
        agree += ok
        hits += bench_route[0] == "HIT"
        per_split.setdefault(q["split"], [0, 0])
        per_split[q["split"]][0] += ok
        per_split[q["split"]][1] += 1
        if not ok:
            diffs.append((q["id"], q["query"], bench_route, port_route, bench["action"], bench.get("reason")))

    with sf() as s:  # dọn
        s.execute(delete(QueryCacheEntry))
        s.commit()

    print(json.dumps({
        "threshold_cosine": th.cosine, "whitelist_margin": config["whitelist"]["margin"],
        "queries": len(queries), "agree": agree, "bench_hits": hits,
        "per_split": {k: f"{a}/{n}" for k, (a, n) in per_split.items()},
        "diffs": diffs[:20],
    }, ensure_ascii=False, indent=2))
    return 0 if agree == len(queries) else 1


if __name__ == "__main__":
    raise SystemExit(main())
