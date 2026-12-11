"""Mức 3: NLI cục bộ (MoritzLaurer/mDeBERTa-v3-base-mnli-xnli) trên pairs.jsonl. Không gọi API.

Mỗi câu trả lời: điểm entailment cao nhất so với từng câu nguồn (và cặp 2 câu liền nhau) trong chunk.
Chạy từ thư mục backend:  python ../Data/grounding_eval/eval_nli.py [cpu|cuda]
"""
import json, sys, time
from pathlib import Path

import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from src.modules.assistant.guards.claim_grounding import _sentences  # noqa: E402

MODEL = "MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"


def main():
    device = sys.argv[1] if len(sys.argv) > 1 else "cpu"
    tok = AutoTokenizer.from_pretrained(MODEL)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL).to(device).eval()
    ent = model.config.label2id.get("entailment", 0)
    chunks = {c["chunk_id"]: c["content"] for c in json.load(open(ROOT / "Data/rag_chunks_with_page_index.json"))}
    pairs = [json.loads(l) for l in open(Path(__file__).with_name("pairs.jsonl"))]

    scores, t0 = [], time.perf_counter()
    for p in pairs:
        sents = _sentences(chunks[p["chunk_id"]])
        premises = sents + [a + ". " + b for a, b in zip(sents, sents[1:])]
        claim_scores = []
        for claim in _sentences(p["answer"]):
            with torch.no_grad():
                x = tok(premises, [claim] * len(premises), truncation=True, max_length=256,
                        padding=True, return_tensors="pt").to(device)
                prob = model(**x).logits.softmax(-1)[:, ent]
            claim_scores.append(prob.max().item())
        scores.append(min(claim_scores))  # mọi câu phải được ủng hộ
    elapsed = (time.perf_counter() - t0) / len(pairs)

    rows = []
    for thr in (0.3, 0.5, 0.7, 0.8, 0.9, 0.95):
        fr = sum(p["supported"] and s < thr for p, s in zip(pairs, scores))
        fa = sum((not p["supported"]) and s >= thr for p, s in zip(pairs, scores))
        rows.append({"nguong": thr, "chan_oan": f"{fr}/50", "lot_cau_sai": f"{fa}/50",
                     "do_chinh_xac": round(1 - (fr + fa) / len(pairs), 3)})
    report = {"model": MODEL, "device": device, "giay_moi_cau_tra_loi": round(elapsed, 3), "theo_nguong": rows,
              "diem": {p["id"]: round(s, 3) for p, s in zip(pairs, scores)}}
    Path(__file__).with_name(f"ket_qua_nli_{device}.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in report.items() if k != "diem"}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
