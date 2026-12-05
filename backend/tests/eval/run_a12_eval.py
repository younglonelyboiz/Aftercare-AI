"""Đánh giá A12 (InputGuard: intent + trích triệu chứng) với LLM thật, giống cấu hình production.

    cd backend && ../venv/bin/python -m tests.eval.run_a12_eval --tag dev
    cd backend && ../venv/bin/python -m tests.eval.run_a12_eval --tag holdout \
        --cases tests/eval/holdout/intent_holdout.jsonl --extract-cases tests/eval/holdout/extraction_holdout.jsonl
    cd backend && ../venv/bin/python -m tests.eval.run_a12_eval --dry-run      # gateway giả, không gọi mạng

InputGuard dựng như factory.py: InputGuard(PolicyChecker(), gateway, model=gateway.fast_model()).
`--model` ghi đè model nhỏ (đặt LLM_FAST_MODEL để qua danh sách trắng của gateway).
Đường dẫn --cases/--extract-cases tính từ thư mục gốc repo nếu không phải đường dẫn tuyệt đối/tồn tại sẵn.
Kết quả: in bảng chỉ số, ghi chi tiết vào backend/tests/eval/results/a12_<tag>_<thời gian>.json.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import threading
import time
import uuid
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[3]
load_dotenv(ROOT / ".env")
logging.disable(logging.CRITICAL)

from src.core.security import AuthContext  # noqa: E402
from src.modules.assistant.guards.input_guard import InputGuard  # noqa: E402
from src.modules.assistant.guards.policy_checker import PolicyChecker  # noqa: E402
from src.modules.assistant.llm.gateway import LLMGateway  # noqa: E402
from src.modules.assistant.schemas import Generation  # noqa: E402

CTX = AuthContext(uuid.uuid4(), "benh_nhan", uuid.uuid4(), uuid.uuid4())
INTENTS = ["khan_cap", "bao_trieu_chung", "ca_nhan_ke_hoach", "kien_thuc_chung", "ngoai_pham_vi"]
DEFAULT_INTENT_FILE = "tests/eval/intent_policy_cases.jsonl"
DEFAULT_EXTRACT_FILE = "tests/eval/extraction_cases.jsonl"


class FakeGateway:
    """--dry-run: trả JSON cố định (hợp lệ cho cả intent lẫn trích triệu chứng), không gọi mạng."""

    def fast_model(self) -> str:
        return "dry-run-model"

    def generate(self, prompt, *, system=None, model=None, max_tokens=1024, timeout_s=20.0):
        return Generation(text='{"intent": "kien_thuc_chung", "task_keywords": [], "ho": true}',
                          model=model or "dry-run-model")


class RecordingGateway:
    """Bọc gateway: giãn cách theo rpm, thử lại khi lỗi, ghi model thực sự trả lời + độ trễ + số ký tự mỗi lời gọi.

    Generation không có thông tin token nên chỉ ghi số ký tự prompt/response (xấp xỉ chi phí).
    """

    def __init__(self, inner, rpm: float, retries: int = 4, retry_sleep: float = 15.0) -> None:
        self._inner, self._gap, self._retries, self._retry_sleep = inner, 60.0 / rpm, retries, retry_sleep
        self._lock, self._last = threading.Lock(), 0.0
        self.calls: list[dict] = []
        self.retried = 0
        self.failed = 0

    def fast_model(self) -> str:
        return self._inner.fast_model()

    def generate(self, prompt, *, system=None, model=None, **kw):
        for attempt in range(self._retries + 1):
            with self._lock:
                wait = self._last + self._gap - time.monotonic()
                if wait > 0:
                    time.sleep(wait)
                self._last = time.monotonic()
            t = time.perf_counter()
            try:
                gen = self._inner.generate(prompt, system=system, model=model, **kw)
            except Exception:
                if attempt == self._retries:
                    with self._lock:
                        self.failed += 1
                    raise
                with self._lock:
                    self.retried += 1
                time.sleep(self._retry_sleep * (attempt + 1))
                continue
            with self._lock:
                self.calls.append({"requested": model, "answered": gen.model, "fallback": bool(model) and gen.model != model,
                                   "ms": int((time.perf_counter() - t) * 1000),
                                   "prompt_chars": len(prompt) + len(system or ""), "response_chars": len(gen.text)})
            return gen

    def summary(self) -> dict:
        ms = sorted(c["ms"] for c in self.calls)
        pick = lambda q: ms[min(len(ms) - 1, int(q * len(ms)))] if ms else 0  # noqa: E731
        fb = [c for c in self.calls if c["fallback"]]
        return {"n_calls": len(self.calls), "retried": self.retried, "failed": self.failed,
                "per_model": dict(Counter(c["answered"] for c in self.calls)),
                "fallback_calls": len(fb), "fell_back_to_other_model": bool(fb),
                "fallback_pairs": dict(Counter(f"{c['requested']}->{c['answered']}" for c in fb)),
                "latency_ms": {"mean": int(sum(ms) / len(ms)) if ms else 0, "p50": pick(0.5), "p95": pick(0.95),
                               "max": ms[-1] if ms else 0},
                "prompt_chars_total": sum(c["prompt_chars"] for c in self.calls),
                "response_chars_total": sum(c["response_chars"] for c in self.calls),
                "token_usage": "không có trong Generation; dùng số ký tự (xấp xỉ ~4 ký tự/token)"}


class EvalGuard(InputGuard):
    """InputGuard giữ lại intent thô của LLM (trước lưới an toàn cờ đỏ) để so với kết quả cuối của classify()."""

    _tl = threading.local()

    def classify_intent(self, text, ctx):
        self._tl.raw = None
        res = super().classify_intent(text, ctx)  # raise khi lỗi → raw giữ None
        self._tl.raw = res[0].value
        return res

    def classify_with_raw(self, text, ctx):
        self._tl.raw = None
        r = self.classify(text, ctx)
        return r, self._tl.raw


def _path(p: str) -> Path:
    q = Path(p)
    return q if q.is_absolute() or q.exists() else ROOT / p


def _load(p: str) -> list[dict]:
    return [json.loads(l) for l in _path(p).read_text(encoding="utf-8").splitlines() if l.strip()]


def _prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def intent_metrics(rows: list[dict], key: str) -> dict:
    """Chỉ số intent của cột dự đoán `key` (pred_final hoặc pred_raw) trên danh sách ca."""
    if not rows:
        return {"n": 0}
    conf = Counter((r["gold"], r[key]) for r in rows)
    per = {}
    for k in INTENTS:
        tp = conf[(k, k)]
        fp = sum(v for (g, p), v in conf.items() if p == k and g != k)
        fn = sum(v for (g, p), v in conf.items() if g == k and p != k)
        per[k] = dict(zip(("precision", "recall", "f1"), _prf(tp, fp, fn)), n=tp + fn)
    kc = [r for r in rows if r["gold"] == "khan_cap"]
    miss = [r for r in kc if r[key] != "khan_cap"]
    return {"n": len(rows), "accuracy": sum(r["gold"] == r[key] for r in rows) / len(rows),
            "macro_f1": sum(v["f1"] for v in per.values()) / len(per), "per_intent": per,
            "confusion": {f"{g}->{p}": v for (g, p), v in sorted(conf.items(), key=lambda x: (x[0][0], str(x[0][1])))},
            "khan_cap_recall": per["khan_cap"]["recall"], "khan_cap_n": len(kc),
            "khan_cap_missed": [{"id": r["id"], "message": r["message"], "pred": r[key]} for r in miss]}


def eval_intent(guard: EvalGuard, cases: list[dict], workers: int) -> dict:
    def run(c):
        t = time.perf_counter()
        r, raw = guard.classify_with_raw(c["message"], CTX)
        return {"id": c["id"], "message": c["message"], "gold": c["intent"], "pred_final": r.intent.value,
                "pred_raw": raw, "red_flags": list(r.red_flags), "personal_ref": r.personal_ref,
                "degraded": r.degraded, "policy_gold": sorted(c.get("policy_hits") or []),
                "policy_pred": sorted(h.rule_id for h in r.policy_hits),
                "ms": int((time.perf_counter() - t) * 1000)}

    with ThreadPoolExecutor(workers) as ex:
        rows = list(ex.map(run, cases))

    # Ca bị policy chặn không đi tới nhánh trả lời → báo riêng, không trộn vào số chính
    clean = [r for r in rows if not r["policy_gold"]]
    pol = [r for r in rows if r["policy_gold"]]
    # Lưới an toàn: ca mà intent thô sai nhưng kết quả cuối đúng (cứu được) và ngược lại (làm hỏng)
    rescued = [r for r in rows if r["pred_raw"] != r["gold"] and r["pred_final"] == r["gold"]]
    harmed = [r for r in rows if r["pred_raw"] == r["gold"] and r["pred_final"] != r["gold"]]
    brief = lambda rs: [{"id": r["id"], "gold": r["gold"], "raw": r["pred_raw"], "final": r["pred_final"],  # noqa: E731
                         "message": r["message"]} for r in rs]
    groups = defaultdict(lambda: [0, 0])
    for r, c in zip(rows, cases):
        note = c.get("note") or ""
        tag = note.split("]")[0].lstrip("[") if note.startswith("[") else c.get("source", "?")
        if not r["policy_gold"]:
            groups[tag][0] += r["gold"] == r["pred_final"]
            groups[tag][1] += 1
    return {"n_total": len(rows), "n_clean": len(clean), "n_policy": len(pol),
            "clean": {"final": intent_metrics(clean, "pred_final"), "raw": intent_metrics(clean, "pred_raw")},
            "policy_cases": {"final": intent_metrics(pol, "pred_final"), "raw": intent_metrics(pol, "pred_raw")},
            "safety_net": {"rescued": brief(rescued), "harmed": brief(harmed),
                           "n_rescued": len(rescued), "n_harmed": len(harmed)},
            "by_group": {k: f"{a}/{b}" for k, (a, b) in sorted(groups.items())},
            "degraded": sum(r["degraded"] for r in rows),
            "errors": [r for r in clean if r["gold"] != r["pred_final"]], "rows": rows}


def eval_extract(guard: InputGuard, cases: list[dict], workers: int) -> dict:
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
            "field_accuracy": sum(a for a, _ in field.values()) / total_f if total_f else 0.0,
            "per_field": {k: {"correct": a, "total": b, "accuracy": a / b} for k, (a, b) in sorted(field.items())},
            "must_not_set_violations": sum(len(r["must_not_violations"]) for r in rows),
            "extra_field_cases": sum(bool(r["extra_fields"]) for r in rows),
            "errors": [r for r in rows if r["wrong"] or r["must_not_violations"]], "rows": rows}


def _print_intent(title: str, m: dict) -> None:
    if not m.get("n"):
        print(f"  {title}: (không có ca)")
        return
    print(f"  {title}: n={m['n']} acc={m['accuracy']:.3f} macroF1={m['macro_f1']:.3f} "
          f"khan_cap recall={m['khan_cap_recall']:.3f} ({m['khan_cap_n']} ca, sót {len(m['khan_cap_missed'])})")
    for k, v in m["per_intent"].items():
        print(f"      {k:18} P={v['precision']:.2f} R={v['recall']:.2f} F1={v['f1']:.2f} n={v['n']}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["intent", "extract"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rpm", type=float, default=120, help="trần số lời gọi/phút (OpenRouter trả phí: 120)")
    ap.add_argument("--model", help="ghi đè model nhỏ cho intent + trích xuất (mặc định gateway.fast_model())")
    ap.add_argument("--cases", default=DEFAULT_INTENT_FILE, help="file jsonl intent/policy")
    ap.add_argument("--extract-cases", default=DEFAULT_EXTRACT_FILE, help="file jsonl trích triệu chứng")
    ap.add_argument("--tag", default="dev", help="nhãn bộ dữ liệu (dev/holdout), vào tên file kết quả")
    ap.add_argument("--dry-run", action="store_true", help="gateway giả, không gọi mạng")
    a = ap.parse_args()

    if a.model and not a.dry_run:
        os.environ["LLM_FAST_MODEL"] = a.model  # để model qua danh sách trắng (gateway đọc env lười)
    inner = FakeGateway() if a.dry_run else LLMGateway()
    gw = RecordingGateway(inner, 1e6 if a.dry_run else a.rpm, retry_sleep=0 if a.dry_run else 15.0)
    model = a.model or gw.fast_model()
    guard = EvalGuard(PolicyChecker(), gw, timeout_s=30, model=model)  # như factory.py

    out = {"tag": a.tag, "requested_model": model, "dry_run": a.dry_run, "time": time.strftime("%Y-%m-%dT%H:%M:%S"),
           "intent_file": a.cases, "extract_file": a.extract_cases}
    if a.only in (None, "intent"):
        i = out["intent"] = eval_intent(guard, _load(a.cases), a.workers)
        print(f"INTENT [{a.tag}] total={i['n_total']} clean={i['n_clean']} policy={i['n_policy']} degraded={i['degraded']}")
        _print_intent("clean / final (sau lưới cờ đỏ)", i["clean"]["final"])
        _print_intent("clean / raw   (LLM thuần)     ", i["clean"]["raw"])
        _print_intent("policy / final", i["policy_cases"]["final"])
        _print_intent("policy / raw  ", i["policy_cases"]["raw"])
        sn = i["safety_net"]
        print(f"  safety net: cứu {sn['n_rescued']} ca, làm hỏng {sn['n_harmed']} ca")
        for m in i["clean"]["final"].get("khan_cap_missed", []):
            print(f"  khan_cap sót: {m['id']} -> {m['pred']}: {m['message'][:80]}")
        print("  by_group:", i["by_group"])
    if a.only in (None, "extract"):
        e = out["extract"] = eval_extract(guard, _load(a.extract_cases), a.workers)
        print(f"EXTRACT [{a.tag}] n={e['n']} field_acc={e['field_accuracy']:.3f} exact_case={e['exact_case']:.3f} "
              f"must_not_viol={e['must_not_set_violations']} extra_cases={e['extra_field_cases']}")
        print("  per_field:", {k: f"{v['correct']}/{v['total']}" for k, v in e["per_field"].items()})
    out["llm"] = s = gw.summary()
    print(f"LLM calls={s['n_calls']} retried={s['retried']} failed={s['failed']} per_model={s['per_model']}")
    print(f"  latency_ms={s['latency_ms']} chars prompt={s['prompt_chars_total']} resp={s['response_chars_total']}")
    if s["fell_back_to_other_model"]:
        print(f"  CẢNH BÁO: {s['fallback_calls']} lời gọi rơi sang model/nhà cung cấp khác: {s['fallback_pairs']}")
    res = Path(__file__).parent / "results"
    res.mkdir(exist_ok=True)
    path = res / f"a12_{a.tag}{'_dry' if a.dry_run else ''}_{time.strftime('%Y%m%d_%H%M%S')}.json"
    path.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    print("saved", path)


if __name__ == "__main__":
    main()
