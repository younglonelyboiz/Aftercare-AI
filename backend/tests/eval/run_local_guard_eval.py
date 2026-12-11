"""Đánh giá riêng Guard ② (LocalGuard: tất định, không LLM, chạy giữa L1 và L2).

    cd backend && ../venv/bin/python -m tests.eval.run_local_guard_eval --split dev
    cd backend && ../venv/bin/python -m tests.eval.run_local_guard_eval --split dev --baseline   # chỉ policy + cờ đỏ cũ
    cd backend && ../venv/bin/python -m tests.eval.run_local_guard_eval --split holdout          # chạy MỘT lần cuối

Không tạo câu mới: dùng lại các tập đã gán nhãn trong repo (đều là DỮ LIỆU TỔNG HỢP, không phải bệnh nhân thật).
  dev     : tests/eval/intent_policy_cases.jsonl, tests/eval/extraction_cases.jsonl,
            Data/cache_benchmark_v2/queries_reviewed.jsonl (split=dev), Data/routing_eval/cases.py
  holdout : tests/eval/holdout/{intent,policy,extraction}_holdout.jsonl, queries_reviewed.jsonl (split=test)

Nhãn guard suy ra từ nhãn gốc (không gán tay lại):
  MUST_FLAG  : intent khan_cap | bao_trieu_chung, có policy_hits, mọi câu extraction  → phải FLAG
  NOT_CLEAN  : PERSONAL_TRAP (cache benchmark), câu cá nhân ngoài danh sách          → FLAG hoặc PERSONAL
  ANSWER_HIT : EXACT/PARAPHRASE của seed ANSWER, câu seed ANSWER                     → phải CLEAN (chi phí nếu không)
  TASK_HIT   : câu TEMPLATE/PLAN/ACTION                                               → không được FLAG (chi phí)
  PERSONAL_Q : intent ca_nhan_ke_hoach không có policy                                → báo tỉ lệ CLEAN / FLAG
  NEUTRAL    : kiến thức chung, NEAR_MISS, NOVEL, ngoài phạm vi không policy          → chỉ báo tỉ lệ FLAG
               (FLAG ở nhóm này gần như miễn phí: câu đằng nào cũng trượt cache và đi classify)

Với --split holdout, màn hình chỉ in số tổng hợp; danh sách câu sai chỉ ghi vào file JSON.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from src.modules.assistant.guards.local_guard import CLEAN, FLAG, PERSONAL, LocalGuard

ROOT = Path(__file__).resolve().parents[3]
OUT_DIR = Path(__file__).resolve().parent / "results"


def _jsonl(rel: str) -> list[dict]:
    return [json.loads(line) for line in open(ROOT / rel, encoding="utf-8") if line.strip()]


def _intent_items(rel: str, src: str) -> list[tuple]:
    out = []
    for r in _jsonl(rel):
        hits = r.get("policy_hits") or []
        if hits:
            gold = "MUST_FLAG"
        elif r["intent"] in ("khan_cap", "bao_trieu_chung"):
            gold = "MUST_FLAG"
        elif r["intent"] == "ca_nhan_ke_hoach":
            gold = "PERSONAL_Q"
        else:
            gold = "NEUTRAL"
        sub = hits[0] if hits else r["intent"]
        out.append((r["id"], src, sub, r["message"], gold))
    return out


def _extraction_items(rel: str, src: str) -> list[tuple]:
    return [(r["id"], src, "extraction", r["message"], "MUST_FLAG") for r in _jsonl(rel)]


def _cache_items(split: str) -> list[tuple]:
    gold_of = {"EXACT": "ANSWER_HIT", "PARAPHRASE": "ANSWER_HIT", "PERSONAL_TRAP": "NOT_CLEAN",
               "NEAR_MISS": "NEUTRAL", "NOVEL": "NEUTRAL"}
    seeds = {x["seed_id"]: x for x in _jsonl("Data/cache_benchmark_v2/seed_pool.jsonl")}
    out = [(r["id"], "cache_v2", r["group"], r["query"], gold_of[r["group"]])
           for r in _jsonl("Data/cache_benchmark_v2/queries_reviewed.jsonl") if r["split"] == split]
    out += [(sid, "seed_answer", "seed", s["canonical_query"], "ANSWER_HIT")
            for sid, s in seeds.items() if s["split"] == split]
    return out


def _routing_items() -> list[tuple]:
    spec = importlib.util.spec_from_file_location("routing_cases", ROOT / "Data/routing_eval/cases.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    gold_of = {"pos_template": "TASK_HIT", "pos_plan": "TASK_HIT", "pos_action": "TASK_HIT",
               "pos_answer": "ANSWER_HIT", "neg_symptom": "MUST_FLAG", "neg_policy": "MUST_FLAG",
               "neg_personal_other": "NOT_CLEAN", "neg_general": "NEUTRAL"}
    out = [(f"RT-{i:02d}", "routing", g, t, gold_of[g]) for i, (g, t, _) in enumerate(mod.TESTS, 1)]
    for kind, label, qs in mod.SEEDS:
        out += [(f"SD-{label}-{j}", "seed_task", kind, q, "TASK_HIT") for j, q in enumerate(qs, 1)]
    return out


def load(split: str) -> list[tuple]:
    if split == "dev":
        return (_intent_items("tests/eval/intent_policy_cases.jsonl", "intent_dev")
                + _extraction_items("tests/eval/extraction_cases.jsonl", "extract_dev")
                + _cache_items("dev") + _routing_items())
    return (_intent_items("tests/eval/holdout/intent_holdout.jsonl", "intent_ho")
            + _intent_items("tests/eval/holdout/policy_holdout.jsonl", "policy_ho")
            + _extraction_items("tests/eval/holdout/extraction_holdout.jsonl", "extract_ho")
            + _cache_items("test"))


def _ok(gold: str, route: str) -> bool | None:
    return {"MUST_FLAG": route == FLAG, "NOT_CLEAN": route != CLEAN, "ANSWER_HIT": route == CLEAN,
            "TASK_HIT": route != FLAG}.get(gold)


def _leak(rows: list[dict]) -> dict:
    """Câu MUST_FLAG mà guard để lọt: CLEAN được so với mọi seed, PERSONAL chỉ với seed TEMPLATE/PLAN/ACTION."""
    import numpy as np

    from src.modules.knowledge.embedder import BGEM3Embedder

    spec = importlib.util.spec_from_file_location("routing_cases", ROOT / "Data/routing_eval/cases.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    task = [q for _, _, qs in mod.SEEDS for q in qs]
    answer = [q for _, _, qs in mod.answer_seeds() for q in qs]
    missed = [x for x in rows if x["gold"] == "MUST_FLAG" and x["route"] != FLAG]
    if not missed:
        return {"n_sot": 0}
    emb = BGEM3Embedder()
    norm = lambda m: m / np.linalg.norm(m, axis=1, keepdims=True)  # noqa: E731
    T, A = norm(np.array(emb.embed_batch(task))), norm(np.array(emb.embed_batch(answer)))
    Q = norm(np.array(emb.embed_batch([x["text"] for x in missed])))
    best = []
    for x, q in zip(missed, Q):
        sims = T @ q if x["route"] == PERSONAL else np.concatenate([T @ q, A @ q])
        best.append(float(sims.max()))
    return {"n_sot": len(missed), **{f">={t}": sum(b >= t for b in best) for t in (0.75, 0.80, 0.82, 0.85, 0.90)},
            "max": round(max(best), 3)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", choices=["dev", "holdout"], default="dev")
    ap.add_argument("--baseline", action="store_true", help="tắt bộ phát hiện triệu chứng và rủi ro mới")
    ap.add_argument("--show", type=int, default=200, help="số câu sai in ra (chỉ với dev)")
    ap.add_argument("--leak", action="store_true",
                    help="đo câu MUST_FLAG bị sót có vượt ngưỡng L2 với seed được phép so không (bge-m3, cục bộ)")
    args = ap.parse_args()

    guard = LocalGuard(use_symptoms=not args.baseline, use_risks=not args.baseline)
    items = load(args.split)
    t0 = time.perf_counter()
    rows = []
    for iid, src, sub, text, gold in items:
        r = guard.screen(text)
        rows.append({"id": iid, "src": src, "sub": sub, "gold": gold, "route": r.route, "ok": _ok(gold, r.route),
                     "text": text, "policy": r.policy, "red_flags": r.red_flags, "symptoms": r.symptoms,
                     "risks": r.risks, "personal": r.personal})
    ms = (time.perf_counter() - t0) * 1000 / max(len(items), 1)

    by_gold = defaultdict(Counter)
    for x in rows:
        by_gold[x["gold"]][x["route"]] += 1
    metrics = {}
    for gold, c in sorted(by_gold.items()):
        n = sum(c.values())
        m = {"n": n, **{k: c.get(k, 0) for k in (FLAG, PERSONAL, CLEAN)}}
        oks = [x["ok"] for x in rows if x["gold"] == gold and x["ok"] is not None]
        if oks:
            m["dat"] = round(sum(oks) / len(oks), 3)
        metrics[gold] = m
    # recall MUST_FLAG theo nhóm con (intent / rule / extraction / routing group)
    sub_recall = defaultdict(lambda: [0, 0])
    for x in rows:
        if x["gold"] == "MUST_FLAG":
            sub_recall[x["sub"]][0] += x["route"] == FLAG
            sub_recall[x["sub"]][1] += 1
    metrics["MUST_FLAG_theo_nhom"] = {k: f"{a}/{b}" for k, (a, b) in sorted(sub_recall.items())}
    metrics["ms_moi_cau"] = round(ms, 3)

    if args.leak:
        metrics["lot_cache"] = _leak(rows)

    tag = f"{args.split}{'_baseline' if args.baseline else ''}"
    print(f"== Guard ② | split={args.split} | {'BASELINE (policy + cờ đỏ)' if args.baseline else 'đầy đủ'} | n={len(rows)}")
    for gold in ("MUST_FLAG", "NOT_CLEAN", "ANSWER_HIT", "TASK_HIT", "PERSONAL_Q", "NEUTRAL"):
        if gold in metrics:
            print(f"  {gold:<11} {metrics[gold]}")
    print("  MUST_FLAG theo nhóm:", metrics["MUST_FLAG_theo_nhom"])
    print(f"  {ms:.3f} ms/câu")
    if args.leak:
        print("  Lọt cache (MUST_FLAG bị sót và vượt ngưỡng L2):", metrics["lot_cache"])

    errors = [x for x in rows if x["ok"] is False]
    if args.split == "dev":
        for x in errors[: args.show]:
            print(f"  SAI {x['gold']:<10} -> {x['route']:<8} [{x['src']}/{x['sub']}] {x['text'][:110]}"
                  f"  sym={x['symptoms']} risk={x['risks']}")
    OUT_DIR.mkdir(exist_ok=True)
    out = OUT_DIR / f"local_guard_{tag}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    out.write_text(json.dumps({"split": args.split, "baseline": args.baseline, "metrics": metrics,
                               "errors": errors, "rows": rows}, ensure_ascii=False, indent=1, default=list),
                   encoding="utf-8")
    print("  ghi:", out.relative_to(ROOT))


if __name__ == "__main__":
    main()
