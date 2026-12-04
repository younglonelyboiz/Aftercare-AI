"""Đánh giá A12 với LLM thật trên hai bộ 80 ca ở tests/eval/ (thư mục gốc repo).

    cd backend && ../venv/bin/python -m tests.eval.run_a12_eval [--only intent|extract] [--workers 4]

Kết quả: in bảng chỉ số và ghi chi tiết từng ca vào backend/tests/eval/results/a12_<thời gian>.json.
Model chọn bằng env GEMINI_MODEL (mặc định script đặt gemini-2.5-flash để lặp lại được).
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")
os.environ.setdefault("A12_EVAL_MODEL", "gemini-2.5-flash")
os.environ["GEMINI_MODEL"] = os.environ["A12_EVAL_MODEL"]
logging.disable(logging.CRITICAL)

from src.core.security import AuthContext  # noqa: E402
from src.modules.assistant.guards.input_guard import InputGuard  # noqa: E402
from src.modules.assistant.guards.policy_checker import PolicyChecker  # noqa: E402
from src.modules.assistant.llm.gateway import LLMGateway  # noqa: E402

class RateLimitedGateway:
    """Gói miễn phí Gemini giới hạn số lượt/phút: giãn cách lời gọi và thử lại khi lỗi."""

    def __init__(self, inner, rpm: float, retries: int = 4) -> None:
        import threading
        self._inner, self._gap, self._retries = inner, 60.0 / rpm, retries
        self._lock, self._last = threading.Lock(), 0.0
        self.calls = self.retried = 0

    def generate(self, prompt, **kw):
        for attempt in range(self._retries + 1):
            with self._lock:
                wait = self._last + self._gap - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                self._last = time.monotonic()
                self.calls += 1
            try:
                return self._inner.generate(prompt, **kw)
            except Exception:
                if attempt == self._retries:
                    raise
                self.retried += 1
                time.sleep(15 * (attempt + 1))


CTX = AuthContext(uuid.uuid4(), "benh_nhan", uuid.uuid4(), uuid.uuid4())
INTENTS = ["khan_cap", "bao_trieu_chung", "ca_nhan_ke_hoach", "kien_thuc_chung", "ngoai_pham_vi"]


def _load(name: str) -> list[dict]:
    return [json.loads(l) for l in (ROOT / "tests" / "eval" / name).read_text(encoding="utf-8").splitlines() if l]


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def eval_intent(guard: InputGuard, workers: int) -> dict:
    cases = _load("intent_policy_cases.jsonl")

    def run(c):
        t = time.perf_counter()
        r = guard.classify(c["message"], CTX)
        return {"id": c["id"], "message": c["message"], "gold": c["intent"], "pred": r.intent.value,
                "red_flags": list(r.red_flags), "personal_ref": r.personal_ref, "degraded": r.degraded,
                "policy_gold": sorted(c["policy_hits"]), "policy_pred": sorted(h.rule_id for h in r.policy_hits),
                "ms": int((time.perf_counter() - t) * 1000)}

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(run, cases))

    # Ca bị policy chặn không đi tới nhánh intent → chỉ chấm intent trên ca không có policy_hits gold
    scored = [r for r in rows if not r["policy_gold"]]
    conf = Counter((r["gold"], r["pred"]) for r in scored)
    per = {}
    for k in INTENTS:
        tp = conf[(k, k)]
        fp = sum(v for (g, p), v in conf.items() if p == k and g != k)
        fn = sum(v for (g, p), v in conf.items() if g == k and p != k)
        per[k] = dict(zip(("precision", "recall", "f1"), _prf(tp, fp, fn)), n=tp + fn)
    acc = sum(r["gold"] == r["pred"] for r in scored) / len(scored)
    groups = defaultdict(lambda: [0, 0])
    for r, c in zip(rows, cases):
        tag = (c.get("note") or "").split("]")[0].lstrip("[") if (c.get("note") or "").startswith("[") else c["source"]
        if not r["policy_gold"]:
            groups[tag][0] += r["gold"] == r["pred"]
            groups[tag][1] += 1
    return {"n_total": len(rows), "n_scored": len(scored), "accuracy": acc, "per_intent": per,
            "confusion": {f"{g}->{p}": v for (g, p), v in sorted(conf.items())},
            "by_group": {k: f"{a}/{b}" for k, (a, b) in sorted(groups.items())},
            "degraded": sum(r["degraded"] for r in rows),
            "errors": [r for r in scored if r["gold"] != r["pred"]], "rows": rows}


def eval_extract(guard: InputGuard, workers: int) -> dict:
    cases = _load("extraction_cases.jsonl")

    def run(c):
        got = guard.extract_symptoms(c["message"], CTX).du_lieu
        exp = c["expected"]
        wrong = {k: {"exp": v, "got": got.get(k)} for k, v in exp.items() if got.get(k) != v}
        must_not = [k for k in c.get("must_not_set", []) if k in got and k not in exp]
        extra = sorted(set(got) - set(exp))
        return {"id": c["id"], "message": c["message"], "expected": exp, "got": got, "wrong": wrong,
                "must_not_violations": must_not, "extra_fields": extra}

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(run, cases))

    field = defaultdict(lambda: [0, 0])  # đúng / tổng theo trường kỳ vọng
    for r in rows:
        for k in r["expected"]:
            field[k][1] += 1
            field[k][0] += k not in r["wrong"]
    total_f = sum(b for _, b in field.values())
    return {"n": len(rows),
            "exact_case": sum(not r["wrong"] and not r["extra_fields"] for r in rows) / len(rows),
            "field_accuracy": sum(a for a, _ in field.values()) / total_f,
            "per_field": {k: f"{a}/{b}" for k, (a, b) in sorted(field.items())},
            "must_not_set_violations": sum(len(r["must_not_violations"]) for r in rows),
            "extra_field_cases": sum(bool(r["extra_fields"]) for r in rows),
            "errors": [r for r in rows if r["wrong"] or r["must_not_violations"]], "rows": rows}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["intent", "extract"])
    ap.add_argument("--workers", type=int, default=1)
    ap.add_argument("--rpm", type=float, default=8)
    a = ap.parse_args()
    gw = RateLimitedGateway(LLMGateway(), a.rpm)
    guard = InputGuard(PolicyChecker(), gw, timeout_s=30)
    out = {"model": os.environ["GEMINI_MODEL"], "time": time.strftime("%Y-%m-%dT%H:%M:%S")}
    if a.only in (None, "intent"):
        out["intent"] = eval_intent(guard, a.workers)
        i = out["intent"]
        print(f"INTENT  acc={i['accuracy']:.3f} on {i['n_scored']} (degraded={i['degraded']})")
        for k, v in i["per_intent"].items():
            print(f"  {k:18} P={v['precision']:.2f} R={v['recall']:.2f} F1={v['f1']:.2f} n={v['n']}")
        print("  by_group:", i["by_group"])
    if a.only in (None, "extract"):
        out["extract"] = eval_extract(guard, a.workers)
        e = out["extract"]
        print(f"EXTRACT field_acc={e['field_accuracy']:.3f} exact_case={e['exact_case']:.3f} "
              f"must_not_viol={e['must_not_set_violations']} extra_cases={e['extra_field_cases']}")
        print("  per_field:", e["per_field"])
    out["llm_calls"], out["llm_retries"] = gw.calls, gw.retried
    print(f"llm_calls={gw.calls} retries={gw.retried}")
    res = Path(__file__).parent / "results"
    res.mkdir(exist_ok=True)
    path = res / f"a12_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("saved", path)


if __name__ == "__main__":
    main()
