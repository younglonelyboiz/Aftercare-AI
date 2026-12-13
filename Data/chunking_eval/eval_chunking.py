"""So sánh 2 cách chia chunk: pipeline cũ (page-aware, 1200 ký tự) và Docling HybridChunker (400 token).

Truy xuất giống production (retriever.py): dense bge-m3 top15 + BM25 (uni+bigram) top15 -> RRF k=60 top15
-> rerank bge-reranker-v2-m3. Không lọc theo kho (Docling chưa gán kho) để hai bên cùng điều kiện.

Nhãn liên quan dùng chung cho cả hai bên, không phụ thuộc chunk_id:
  chunk liên quan  <=>  >= COVER tỉ lệ cặp âm tiết (bigram) của chunk nằm trong nội dung các chunk vàng (golden_dataset_v2)
Chạy từ thư mục backend:  python ../Data/chunking_eval/eval_chunking.py
"""
import json, re, statistics as st, sys, time
from pathlib import Path

import numpy as np
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer

ROOT = Path(__file__).resolve().parents[2]
import os
COVER = float(os.getenv("COVER", "0.5"))
KS = (1, 3, 5)


def words(t):
    return re.findall(r"\w+", t.lower())


def bigrams(t):
    w = words(t)
    return {f"{a}_{b}" for a, b in zip(w, w[1:])}


def bm25_tokens(t):
    w = words(t)
    return w + [f"{a}_{b}" for a, b in zip(w, w[1:])]


def load():
    old = [{"chunk_id": c["chunk_id"], "content": c["content"], "title": c["metadata"].get("section_title", "")}
           for c in json.load(open(ROOT / "Data/rag_chunks_with_page_index.json"))]
    new = [{"chunk_id": c["chunk_id"], "content": c["content"], "title": c["section_title"]}
           for c in json.load(open(Path(__file__).with_name("docling_chunks.json")))]
    gold = json.load(open(ROOT / "Data/golden_dataset_v2.json"))
    return old, new, gold


def intrinsic(chunks):
    lens = [len(c["content"]) for c in chunks]
    cut = sum(not re.search(r"[.!?:;)\]|]\s*$", c["content"].strip()) for c in chunks)  # kết thúc giữa câu
    tiny = sum(l < 200 for l in lens)
    return {"so_chunk": len(chunks), "ky_tu_tb": round(st.mean(lens)), "trung_vi": int(st.median(lens)),
            "min": min(lens), "max": max(lens), "duoi_200_ky_tu": tiny,
            "ket_thuc_giua_cau": f"{cut}/{len(chunks)}"}


def evaluate(name, chunks, gold, emb, rr, old_by_id, exact=False):
    texts = [c["content"] for c in chunks]
    E = emb.encode(texts, batch_size=8, normalize_embeddings=True, show_progress_bar=False)
    bm = BM25Okapi([bm25_tokens(c["content"] + " " + (c["title"] or "")) for c in chunks])
    cw = [bigrams(t) for t in texts]
    m = {f"hit@{k}": [] for k in KS} | {"mrr@5": [], "n_lien_quan": [], "ms": []}
    for g in gold:
        gold_words = set().union(*(bigrams(old_by_id[i]) for i in g["ground_truth_chunk_ids"] if i in old_by_id))
        rel = ({i for i, c in enumerate(chunks) if c["chunk_id"] in g["ground_truth_chunk_ids"]} if exact else
               {i for i, w in enumerate(cw) if w and len(w & gold_words) / len(w) >= COVER})
        t = time.perf_counter()
        q = g["patient_query"]
        dense = list(np.argsort(-(E @ emb.encode(q, normalize_embeddings=True)))[:15])
        sc = bm.get_scores(bm25_tokens(q))
        sparse = [i for i in np.argsort(-sc)[:15] if sc[i] > 0]
        rrf = {}
        for lst in (dense, sparse):
            for r, i in enumerate(lst, 1):
                rrf[i] = rrf.get(i, 0) + 1 / (60 + r)
        cand = [i for i, _ in sorted(rrf.items(), key=lambda x: -x[1])[:15]]
        s = rr.predict([[q, texts[i]] for i in cand], batch_size=8)
        ranked = [i for _, i in sorted(zip(s, cand), key=lambda x: -x[0])]
        m["ms"].append((time.perf_counter() - t) * 1000)
        m["n_lien_quan"].append(len(rel))
        for k in KS:
            m[f"hit@{k}"].append(float(any(i in rel for i in ranked[:k])))
        m["mrr@5"].append(next((1 / r for r, i in enumerate(ranked[:5], 1) if i in rel), 0.0))
    return {k: round(st.mean(v), 3) for k, v in m.items()}


def main():
    old, new, gold = load()
    old_by_id = {c["chunk_id"]: c["content"] for c in old}
    emb = SentenceTransformer("BAAI/bge-m3", device="cuda", model_kwargs={"torch_dtype": "float16"})
    emb.max_seq_length = 1024
    rr = CrossEncoder("BAAI/bge-reranker-v2-m3", device="cuda", model_kwargs={"torch_dtype": "float16"})
    report = {"cover": COVER, "so_cau_hoi": len(gold)}
    for name, chunks in (("cu_page_aware_1200", old), ("docling_hybrid_400", new)):
        report[name] = {"noi_tai": intrinsic(chunks), "truy_xuat": evaluate(name, chunks, gold, emb, rr, old_by_id)}
    report["cu_page_aware_1200"]["truy_xuat_nhan_goc_chunk_id"] = evaluate("cu", old, gold, emb, rr, old_by_id, exact=True)
    Path(__file__).with_name("ket_qua.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
