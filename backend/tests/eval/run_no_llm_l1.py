"""Đo L1 (khớp nguyên văn sau chuẩn hoá) cho nút bấm. Không LLM, không Redis thật (client giả trong RAM).

Nạp seed ANSWER / TEMPLATE / PLAN vào L1 bằng code thật (cache.service.normalize + RedisExactCache);
ACTION không nạp. Gửi lại từng câu seed nguyên văn và các biến thể khoảng trắng / hoa thường / dấu câu / bỏ dấu.
Ghi thêm: câu seed nào bị cổng hiện tại của node l1_lookup bỏ qua L1 (policy / cờ đỏ / chỉ dấu cá nhân).

Chạy từ backend/: ../venv/bin/python -m tests.eval.run_no_llm_l1
"""
from __future__ import annotations

import json
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Data/routing_eval"))
from cases import SEEDS, answer_seeds  # noqa: E402

from src.modules.assistant.guards import personal_reference, red_flags  # noqa: E402
from src.modules.assistant.guards.policy_checker import PolicyChecker  # noqa: E402
from src.modules.cache.l1_redis import RedisExactCache  # noqa: E402
from src.modules.cache.schemas import CacheEntry  # noqa: E402
from src.modules.cache.service import normalize  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
L1_INTENT = "kien_thuc_chung"  # khoá L1 hiện tại (node l1_lookup) dùng intent cố định này
VERSIONS = {"lang": "vi"}


class FakeRedis:
    def __init__(self):
        self.kv, self.sets = {}, defaultdict(set)

    def get(self, k):
        return self.kv.get(k)

    def set(self, k, v, ex=None):
        self.kv[k] = v

    def sadd(self, k, v):
        self.sets[k].add(v)

    def expire(self, k, t):
        pass


def strip_accents(s):
    import unicodedata
    s = unicodedata.normalize("NFD", s)
    return "".join(c for c in s if unicodedata.category(c) != "Mn").replace("đ", "d").replace("Đ", "D")


VARIANTS = {
    "nguyen_van": lambda s: s,
    "chu_thuong": lambda s: s.lower(),
    "chu_hoa": lambda s: s.upper(),
    "khoang_trang_thua": lambda s: "  " + s.replace(" ", "   ") + "  ",
    "xuong_dong_tab": lambda s: s.replace(" ", "\t", 1).replace(" ", "\n", 1),
    "bo_dau_cau": lambda s: s.rstrip("?.!"),
    "them_dau_cau": lambda s: s.rstrip("?.!") + " ??!",
    "dau_phay_chen": lambda s: s.replace(" ", ", ", 1),
    "bo_dau_tieng_viet": strip_accents,
    "nfd_unicode": lambda s: __import__("unicodedata").normalize("NFD", s),
}


def pct(xs, q):
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, int(q * len(xs)))], 4) if xs else None


def main():
    seeds = [(kind, label, q) for kind, label, qs in SEEDS + answer_seeds() for q in qs]
    r = FakeRedis()
    l1 = RedisExactCache(redis_client=r)
    loaded = 0
    for kind, label, q in seeds:
        if kind == "ACTION":
            continue
        nq = normalize(q, L1_INTENT, VERSIONS)
        l1.put(CacheEntry(query=nq, response=json.dumps({"kind": kind, "label": label}), citations=(),
                          source_snapshot={}), entry_id=f"{kind}:{label}")
        loaded += 1

    # va chạm khoá giữa các seed (khác entry, cùng khoá chuẩn hoá)
    by_key = defaultdict(set)
    for kind, label, q in seeds:
        by_key[normalize(q, L1_INTENT, VERSIONS).query_hash].add(f"{kind}:{label}")
    collisions = [sorted(v) for v in by_key.values() if len(v) > 1]

    pol = PolicyChecker()
    rows, get_ms, norm_ms = [], [], []
    for kind, label, q in seeds:
        hits, flags = pol.check(q), red_flags.detect(q)
        personal, _ = personal_reference.detect(q)
        gate_skip = bool(hits or flags or personal)
        res = {}
        for vname, fn in VARIANTS.items():
            text = fn(q)
            t0 = time.perf_counter()
            nq = normalize(text, L1_INTENT, VERSIONS)
            t1 = time.perf_counter()
            cand = l1.get(nq)
            t2 = time.perf_counter()
            norm_ms.append((t1 - t0) * 1000)
            get_ms.append((t2 - t0) * 1000)
            got = cand.entry_id if cand else None
            want = None if kind == "ACTION" else f"{kind}:{label}"
            res[vname] = {"ok": got == want, "got": got}
        rows.append({"kind": kind, "label": label, "text": q, "variants": res,
                     "gate_hien_tai_bo_qua_L1": gate_skip,
                     "ly_do_gate": {"policy": [getattr(h, "rule_id", str(h)) for h in hits], "red_flags": list(flags),
                                    "personal": personal}})

    # biến thể sai 1 từ: không được trúng entry
    near = [("Hôm qua tôi đã uống thuốc đủ chưa?", None), ("Tuần trước tôi uống thuốc có đều không?", None),
            ("Khi nào tôi tái khám lại?", None), ("Tôi đang được kê những thuốc gì vậy?", None)]
    near_rows = []
    for text, want in near:
        cand = l1.get(normalize(text, L1_INTENT, VERSIONS))
        near_rows.append({"text": text, "got": cand.entry_id if cand else None, "ok": (cand.entry_id if cand else None) == want})

    # benchmark EXACT (biến thể chuẩn hoá của seed ANSWER)
    bench = []
    for line in (ROOT / "Data/cache_benchmark_v2/queries_reviewed.jsonl").read_text(encoding="utf-8").splitlines():
        x = json.loads(line)
        if x["expected_action"] != "L1_EXACT":
            continue
        cand = l1.get(normalize(x["query"], L1_INTENT, VERSIONS))
        got = cand.entry_id.split(":", 1)[1] if cand else None
        bench.append({"id": x["id"], "query": x["query"], "tags": x["tags"], "got": got, "ok": got in x["acceptable_seed_ids"]})

    summary = {"n_seed": len(seeds), "n_loaded_L1": loaded, "collisions": collisions,
               "by_kind_variant": {}, "gate_hien_tai_bo_qua_L1": dict(Counter(
                   r["kind"] for r in rows if r["gate_hien_tai_bo_qua_L1"])),
               "n_by_kind": dict(Counter(r["kind"] for r in rows)),
               "near_one_word_wrong_hits": sum(not x["ok"] for x in near_rows),
               "benchmark_exact": {"k": sum(b["ok"] for b in bench), "n": len(bench)}}
    for kind in ("ANSWER", "TEMPLATE", "PLAN", "ACTION"):
        kr = [r for r in rows if r["kind"] == kind]
        summary["by_kind_variant"][kind] = {v: f"{sum(r['variants'][v]['ok'] for r in kr)}/{len(kr)}" for v in VARIANTS}
    out = {"meta": {"time": datetime.now().isoformat(timespec="seconds"),
                    "note": "Dữ liệu tổng hợp (seed docs/DANH_SACH_CAU_CACHE.md + seed_pool). Redis giả trong RAM: "
                            "thời gian không gồm mạng/Redis thật. ACTION đúng = MISS (không có trong L1). "
                            "Khoá L1 dùng intent cố định 'kien_thuc_chung' như node l1_lookup hiện tại."},
           "summary": summary,
           "latency_ms": {"normalize": {"p50": pct(norm_ms, .5), "p95": pct(norm_ms, .95)},
                          "l1_get_total": {"p50": pct(get_ms, .5), "p95": pct(get_ms, .95), "n": len(get_ms)}},
           "near": near_rows, "benchmark_exact": bench, "rows": rows}
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"no_llm_l1_{datetime.now():%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path)
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    print(out["latency_ms"])


if __name__ == "__main__":
    main()
