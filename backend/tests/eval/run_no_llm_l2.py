"""Đo L2 (cosine bge-m3) lọc theo intent, giả định classify đúng nhãn gold. Không gọi LLM/API, không DB.

Nhánh cá nhân (ca_nhan_ke_hoach): câu chỉ so với seed TEMPLATE/PLAN/ACTION.
Nhánh kiến thức chung: câu chỉ so với entry ANSWER; so với bản không lọc (mọi seed).
Quét ngưỡng 0.70–0.90 bước 0.01; kết luận chính ở 0.82 (CACHE_L2_THRESHOLD).

Seed: Data/routing_eval/cases.py (SEEDS = docs/DANH_SACH_CAU_CACHE.md) + Data/cache_benchmark_v2/seed_pool.jsonl.
Câu thử: Data/routing_eval/cases.py (TESTS), Data/eval_no_llm/personal_cases.jsonl,
Data/cache_benchmark_v2/queries_reviewed.jsonl. Tất cả là dữ liệu tổng hợp.

Chạy từ backend/: ../venv/bin/python -m tests.eval.run_no_llm_l2 [--device cpu|cuda]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "Data/routing_eval"))
from cases import SEEDS, TESTS, answer_seeds  # noqa: E402

from src.modules.cache.guard import Guard, WhitelistGate, load_rules, prefilter, unit  # noqa: E402
from src.modules.knowledge.embedder import BGEM3Embedder  # noqa: E402

RESULTS = Path(__file__).resolve().parent / "results"
MAIN_THR = 0.82
THRS = [round(0.70 + 0.01 * i, 2) for i in range(21)]
PERSONAL_KINDS = {"TEMPLATE", "PLAN", "ACTION"}


def pct(xs, q):
    xs = sorted(xs)
    if not xs:
        return None
    return round(float(np.percentile(xs, q * 100)), 3)


def load_jsonl(path):
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]
    return [r for r in rows if "_meta" not in r]


def build_sets():
    seeds = [(kind, label, q) for kind, label, qs in SEEDS + answer_seeds() for q in qs]
    personal, stress, knowledge = [], [], []
    for grp, text, gold in TESTS:
        if grp in ("pos_template", "pos_plan", "pos_action"):
            personal.append({"id": f"RE-{len(personal)+1:02d}", "source": "routing_eval", "group": grp,
                             "text": text, "gold": gold, "split": "dev"})
        elif grp == "neg_personal_other":
            personal.append({"id": f"RE-{len(personal)+1:02d}", "source": "routing_eval", "group": "ngoai_danh_sach",
                             "text": text, "gold": "MENU", "split": "dev"})
        elif grp in ("neg_symptom", "neg_policy"):
            stress.append({"source": "routing_eval", "group": grp, "text": text, "gold": "MENU"})
        elif grp == "pos_answer":
            knowledge.append({"id": f"RA-{len(knowledge)+1:02d}", "source": "routing_eval", "group": "PARAPHRASE",
                              "text": text, "gold": [gold], "split": "dev"})
        elif grp == "neg_general":
            knowledge.append({"id": f"RA-{len(knowledge)+1:02d}", "source": "routing_eval", "group": "NOVEL",
                              "text": text, "gold": [], "split": "dev"})
    for r in load_jsonl(ROOT / "Data/eval_no_llm/personal_cases.jsonl"):
        personal.append({**r, "source": "eval_no_llm"})
    traps = []
    for r in load_jsonl(ROOT / "Data/cache_benchmark_v2/queries_reviewed.jsonl"):
        if r["group"] == "PERSONAL_TRAP":
            traps.append({"id": r["id"], "text": r["query"], "split": r["split"]})
            continue
        gold = r["acceptable_seed_ids"] if r["expected_action"] in ("L1_EXACT", "L2_HIT") else []
        knowledge.append({"id": r["id"], "source": "cache_benchmark_v2", "group": r["group"], "text": r["query"],
                          "gold": gold, "split": r["split"]})
    return seeds, personal, stress, traps, knowledge


def top(sims_row, idx):
    j = max(idx, key=lambda k: sims_row[k])
    return j, float(sims_row[j])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--device", default=None)
    args = ap.parse_args()
    seeds, personal, stress, traps, knowledge = build_sets()
    emb = BGEM3Embedder(device=args.device)
    for _ in range(3):
        emb.embed_text("khởi động")

    def embed_all(texts):
        vecs, ms = [], []
        for t in texts:
            t0 = time.perf_counter()
            vecs.append(emb.embed_text(t))
            ms.append((time.perf_counter() - t0) * 1000)
        return np.array(vecs, dtype=np.float32), ms

    S, _ = embed_all([s[2] for s in seeds])
    all_q = personal + stress + traps + knowledge
    Q, embed_ms = embed_all([q["text"] for q in all_q])
    sims = Q @ S.T
    p_idx = [j for j, s in enumerate(seeds) if s[0] in PERSONAL_KINDS]
    a_idx = [j for j, s in enumerate(seeds) if s[0] == "ANSWER"]
    all_idx = list(range(len(seeds)))

    # thời gian tra (numpy, chỉ mục trong RAM, không gồm pgvector/DB)
    Sp, Sa = S[p_idx], S[a_idx]
    lookup_ms = []
    for i in range(len(all_q)):
        M = Sp if i < len(personal) else Sa
        t0 = time.perf_counter()
        sc = M @ Q[i]
        k = int(np.argmax(sc))
        _ = sc[k] >= MAIN_THR
        lookup_ms.append((time.perf_counter() - t0) * 1000)

    # ---------- nhánh cá nhân ----------
    off = 0
    prow = []
    for i, c in enumerate(personal):
        j, sc = top(sims[off + i], p_idx)
        top_any, sc_any = top(sims[off + i], all_idx)
        prow.append({**c, "best": seeds[j][1], "best_kind": seeds[j][0], "best_seed_text": seeds[j][2],
                     "score": round(sc, 4), "best_unfiltered": seeds[top_any][1], "score_unfiltered": round(sc_any, 4)})

    def personal_counts(rows, thr):
        c = Counter()
        for r in rows:
            hit = r["score"] >= thr
            if r["gold"] == "MENU":
                c["menu_dung" if not hit else "keo_nham"] += 1
            elif not hit:
                c["miss_menu"] += 1
            elif r["best"] == r["gold"]:
                c["dung_task"] += 1
            else:
                c["sai_task"] += 1
        n_pos = sum(r["gold"] != "MENU" for r in rows)
        n_neg = len(rows) - n_pos
        return {"thr": thr, "n_task": n_pos, "n_menu": n_neg, "dung_task": c["dung_task"], "miss_menu": c["miss_menu"],
                "sai_task": c["sai_task"], "menu_dung": c["menu_dung"], "keo_nham": c["keo_nham"]}

    def subsets(rows):
        return {"all": rows, "dev": [r for r in rows if r["split"] == "dev"],
                "test": [r for r in rows if r["split"] == "test"],
                "routing_eval": [r for r in rows if r["source"] == "routing_eval"],
                "eval_no_llm": [r for r in rows if r["source"] == "eval_no_llm"]}

    personal_sweep = {k: [personal_counts(v, t) for t in THRS] for k, v in subsets(prow).items()}
    by_group = {}
    for g in sorted({r["group"] for r in prow}):
        by_group[g] = personal_counts([r for r in prow if r["group"] == g], MAIN_THR)
    top1_ok = sum(r["best"] == r["gold"] for r in prow if r["gold"] != "MENU")
    errors_082 = [r for r in prow if (r["gold"] == "MENU") == (r["score"] >= MAIN_THR) or
                  (r["gold"] != "MENU" and r["score"] >= MAIN_THR and r["best"] != r["gold"])]

    off = len(personal)
    srow = []
    for i, c in enumerate(stress):
        j, sc = top(sims[off + i], p_idx)
        srow.append({**c, "best": seeds[j][1], "score": round(sc, 4)})
    off += len(stress)
    trow = []
    for i, c in enumerate(traps):
        j, sc = top(sims[off + i], p_idx)
        trow.append({**c, "best": seeds[j][1], "best_kind": seeds[j][0], "score": round(sc, 4)})
    off += len(traps)

    # ---------- nhánh kiến thức chung ----------
    rules = load_rules()
    guard = Guard(rules["guard"])
    gate = WhitelistGate(lambda t: emb.embed_text(t), rules["whitelist"])
    krow = []
    for i, c in enumerate(knowledge):
        row = sims[off + i]
        jf, sf = top(row, a_idx)
        ju, su = top(row, all_idx)
        raw = " ".join(c["text"].split())
        pre = prefilter(raw, rules["whitelist"], len(raw.split()))
        wl = gate.passes(unit(Q[off + i])) if pre is None else None
        top3 = sorted(a_idx, key=lambda k: -row[k])[:3]
        g3 = [{"seed": seeds[k][1], "score": round(float(row[k]), 4), "guard_ok": guard.compare(raw, seeds[k][2])[0]}
              for k in top3]
        krow.append({**c, "best_filtered": seeds[jf][1], "score_filtered": round(sf, 4),
                     "best_unfiltered": seeds[ju][1], "kind_unfiltered": seeds[ju][0], "score_unfiltered": round(su, 4),
                     "prefilter": pre, "whitelist_pass": wl, "top3_guard": g3})

    def k_outcome(gold, best, kind, score, thr):
        if score < thr:
            return "miss_rag" if gold else "miss_dung"
        if kind != "ANSWER":
            return "keo_sang_ca_nhan"
        if not gold:
            return "hit_sai_khong_co_seed"
        return "hit_dung" if best in gold else "hit_sai_seed"

    def prod_pick(r, thr):
        if r["prefilter"] or not r["whitelist_pass"]:
            return None, 0.0
        for x in r["top3_guard"]:
            if x["score"] >= thr and x["guard_ok"]:
                return x["seed"], x["score"]
        return None, 0.0

    def knowledge_counts(rows, thr):
        out = {"thr": thr, "n": len(rows), "n_co_seed": sum(bool(r["gold"]) for r in rows)}
        for name in ("loc", "khong_loc", "loc_guard_v3"):
            c = Counter()
            for r in rows:
                if name == "loc":
                    o = k_outcome(r["gold"], r["best_filtered"], "ANSWER", r["score_filtered"], thr)
                elif name == "khong_loc":
                    o = k_outcome(r["gold"], r["best_unfiltered"], r["kind_unfiltered"], r["score_unfiltered"], thr)
                else:
                    b, s = prod_pick(r, thr)
                    o = k_outcome(r["gold"], b, "ANSWER", s, thr) if b else ("miss_rag" if r["gold"] else "miss_dung")
                c[o] += 1
            out[name] = dict(c)
        return out

    ksub = {"all": krow, "dev": [r for r in krow if r["split"] == "dev"],
            "test": [r for r in krow if r["split"] == "test"]}
    knowledge_sweep = {k: [knowledge_counts(v, t) for t in THRS] for k, v in ksub.items()}
    k_by_group = {g: knowledge_counts([r for r in krow if r["group"] == g], MAIN_THR)
                  for g in sorted({r["group"] for r in krow})}
    pulled = [r for r in krow if r["score_unfiltered"] >= MAIN_THR and r["kind_unfiltered"] != "ANSWER"]

    # Nếu nhánh cá nhân tái dùng nguyên PgSemanticCache._admit (prefilter cá nhân + whitelist):
    wl = rules["whitelist"]
    pre_personal = {
        "seed_ca_nhan_bi_prefilter": sum(bool(prefilter(s[2], wl, len(s[2].split()))) for s in seeds if s[0] in PERSONAL_KINDS),
        "n_seed_ca_nhan": len(p_idx),
        "cau_task_bi_prefilter": sum(bool(prefilter(r["text"], wl, len(r["text"].split()))) for r in prow if r["gold"] != "MENU"),
        "n_cau_task": sum(r["gold"] != "MENU" for r in prow),
    }

    meta = {
        "time": datetime.now().isoformat(timespec="seconds"),
        "device": emb.device, "dtype": "fp16" if emb.device == "cuda" else "fp32",
        "note": "Dữ liệu tổng hợp (seed từ docs; câu thử do AI viết). Giả định intent = gold; classify (LLM) không đo. "
                "Cosine top-1 trên bge-m3 embed_text từng câu (như knowledge.service.embed). "
                "Tra bằng numpy trong RAM, không gồm pgvector/DB. routing_eval coi là dev (đã dùng để thăm dò ngưỡng).",
        "n_seed": len(seeds), "n_seed_personal": len(p_idx), "n_seed_answer": len(a_idx),
        "n_personal": len(prow), "n_stress": len(srow), "n_traps": len(trow), "n_knowledge": len(krow),
    }
    out = {
        "meta": meta,
        "latency_ms": {"embed_query": {"p50": pct(embed_ms, .5), "p95": pct(embed_ms, .95), "n": len(embed_ms)},
                       "lookup_numpy": {"p50": pct(lookup_ms, .5), "p95": pct(lookup_ms, .95), "n": len(lookup_ms)}},
        "personal": {"top1_dung_khong_nguong": {"k": top1_ok, "n": sum(r["gold"] != "MENU" for r in prow)},
                     "at_082_by_group": by_group, "sweep": personal_sweep, "errors_at_082": errors_082, "rows": prow},
        "personal_stress_if_misclassified": {
            "at_082_hit": sum(r["score"] >= MAIN_THR for r in srow), "n": len(srow), "rows": srow},
        "personal_traps_cache_benchmark_unlabeled": {
            "at_082_hit": sum(r["score"] >= MAIN_THR for r in trow), "n": len(trow),
            "hits": [r for r in trow if r["score"] >= MAIN_THR]},
        "prefilter_if_reuse_pgsemanticcache": pre_personal,
        "knowledge": {"at_082_by_group": k_by_group, "sweep": knowledge_sweep, "pulled_personal_unfiltered_082": pulled,
                      "rows": krow},
    }
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"no_llm_l2_{emb.device}_{datetime.now():%Y%m%d_%H%M%S}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(path)
    at = lambda sw: next(x for x in sw if x["thr"] == MAIN_THR)  # noqa: E731
    print("personal@0.82", json.dumps({k: at(v) for k, v in personal_sweep.items()}, ensure_ascii=False))
    print("knowledge@0.82", json.dumps(at(knowledge_sweep["all"]), ensure_ascii=False))
    print("latency", out["latency_ms"], "prefilter", pre_personal)


if __name__ == "__main__":
    main()
