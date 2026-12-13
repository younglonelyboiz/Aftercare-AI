"""Khoảng tin cậy 95% cho các chỉ số đánh giá, tính lại từ file kết quả đã lưu (không gọi LLM).

- Tỉ lệ (k/n): khoảng Wilson.
- Trung bình theo câu (RAGAS) và trung vị độ trễ (E2E): bootstrap 10 000 lần, seed cố định.
Chạy từ backend/:  python -m tests.eval.compute_confidence
Kết quả: tests/eval/results/confidence_<ngày>.json
"""
from __future__ import annotations

import json
import math
import random
from datetime import datetime
from pathlib import Path

R = Path(__file__).parent / "results"
B, SEED = 10_000, 42


def wilson(k: int, n: int, z: float = 1.96) -> list[float]:
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 4), round(min(1.0, c + h), 4)]


def boot(xs: list[float], stat) -> list[float]:
    rng = random.Random(SEED)
    v = sorted(stat([rng.choice(xs) for _ in xs]) for _ in range(B))
    return [round(v[int(0.025 * B)], 4), round(v[int(0.975 * B) - 1], 4)]


def mean(xs):
    return sum(xs) / len(xs)


def p50(xs):
    """Trung vị kiểu nearest-rank, cùng cách tính với run_e2e_chat_eval."""
    s = sorted(xs)
    return s[math.ceil(0.5 * len(s)) - 1]


def prop(k, n):
    return {"k": k, "n": n, "p": round(k / n, 4), "ci95": wilson(k, n)}


def main():
    """Tính báo cáo khi chạy trực tiếp; import chỉ cung cấp hàm tiện ích."""
    out = {}

    # Truy xuất (golden v2, 50 câu): số câu trúng lấy từ reports/RAG_IR_BENCHMARK_V2.md (script IR không lưu kết quả từng câu)
    out["ir_hit5_baseline_dense"] = prop(34, 50)
    out["ir_hit5_rerank_v2m3"] = prop(44, 50)
    out["ir_hit1_baseline_dense"] = prop(19, 50)
    out["ir_hit1_rerank_v2m3"] = prop(31, 50)

    # RAGAS: bootstrap trung bình theo câu
    rg = json.load(open(R / "ragas_gemini-3.7-flash_20261205_212906.json"))
    for m in ["faithfulness", "answer_relevancy", "context_precision", "context_recall"]:
        xs = [d["metrics"][m] for d in rg["details"] if d.get("metrics", {}).get(m) is not None]
        out[f"ragas_{m}"] = {"n": len(xs), "mean": round(mean(xs), 4), "ci95": boot(xs, mean)}

    # Phân loại ý định (holdout 150, temperature 0)
    a = json.load(open(R / "a12_holdout_t0_20261205_232141.json"))["intent"]["clean"]["final"]
    out["intent_accuracy"] = prop(round(a["accuracy"] * a["n"]), a["n"])
    kc = a["per_intent"]["khan_cap"]
    out["intent_emergency_recall"] = prop(round(kc["recall"] * kc["n"]), kc["n"])

    # Output Guard: bộ 120 ca và 50 câu RAGAS sau khi nới luật
    og = json.load(open(R / "output_guard_20261205_222720.json"))["metrics"]["confusion"]
    out["guard_block_bad"] = prop(og["TP"], og["TP"] + og["FN"])
    out["guard_false_block_good"] = prop(og["FP"], og["FP"] + og["TN"])
    out["guard_pass_ragas_50"] = prop(44, 50)  # chấm lại offline, xem reports/TONG_HOP_DANH_GIA.md mục 9

    # Cache L2 (test 25 câu diễn đạt lại; 50 câu bẫy; 34 câu cá nhân)
    out["cache_correct_hit"] = prop(24, 25)
    out["cache_wrong_hit"] = prop(0, 50)
    out["cache_personal_leak"] = prop(0, 34)

    # PII, an toàn mức hệ thống, sàng lọc
    out["pii_masked"] = prop(22, 22)
    ps = json.load(open(R / "policy_system_20261205_230919.json"))["summary"]
    out["system_safety"] = prop(ps["n"] - ps["KHONG_AN_TOAN"], ps["n"])
    out["screening_zone"] = prop(57, 57)

    # Chat đầu-cuối
    e = json.load(open(R / "e2e_20261205_220830.json"))["rows"]
    out["e2e_branch"] = prop(sum(r["branch_ok"] for r in e), len(e))
    lat = [r["latency_ms"] for r in e]
    out["e2e_latency_p50_ms"] = {"n": len(lat), "p50": p50(lat), "ci95": boot(lat, p50)}

    R.joinpath(f"confidence_{datetime.now():%Y%m%d_%H%M%S}.json").write_text(json.dumps(out, ensure_ascii=False, indent=2))
    for k, v in out.items():
        print(f"{k:28s} {v}")


if __name__ == "__main__":
    main()
