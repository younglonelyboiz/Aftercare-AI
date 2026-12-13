"""Chạy toàn bộ thực nghiệm cô lập (B0 + E1..E8) và đo Latency CPU cho bàn giao PDF -> IR.

Tuân thủ nghiêm ngặt TARGET_PIPELINE_PDF_DEN_IR.md:
- Không sửa/ghi đè Data/embedded_rag_chunks_bge_m3.json hay Data/seeds/embedded_rag_chunks_bge_m3.json.
- Kiểm tra SHA-256 (LF) == 738b9539e5f9cb86b5a26b0b28765528179f5c2f06425f122d3eb78eddc822ad trước và sau khi chạy.
- Mọi cấu hình đánh giá chất lượng chính đều giữ rerank_k <= 15.
- Không dùng gold để chèn ứng viên, sửa chữ hay gian lận nhãn.
- Mọi artifact thử nghiệm ghi riêng vào Data/ir_pipeline_eval/20261211_experiments/.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
import os
import re
import sys
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, Callable

import numpy as np
import pymupdf
import torch
from rank_bm25 import BM25Okapi
from sentence_transformers import CrossEncoder, SentenceTransformer
from transformers import AutoTokenizer

ROOT = Path(r"d:\Aftercare-AI")
sys.path.insert(0, str(ROOT / "backend"))

from src.modules.knowledge.ingest.cleaner import clean_vietnamese_text
from src.modules.knowledge.ingest.labeler import KHO_1, KHO_2, CRITICAL, HIGH_RISK, STANDARD, label_page
from src.modules.knowledge.ingest.quality_pdf import extract_pages, chunk_pages, word_coverage, normalize, flatten
from src.modules.knowledge.query_router import QueryRouter

OUT_DIR = ROOT / "Data/ir_pipeline_eval/20261211_experiments"
OUT_DIR.mkdir(parents=True, exist_ok=True)
CACHE_DIR = OUT_DIR / "cache"
CACHE_DIR.mkdir(exist_ok=True)

SACRED_LF_SHA = "738b9539e5f9cb86b5a26b0b28765528179f5c2f06425f122d3eb78eddc822ad"
EMB_MODEL = "BAAI/bge-m3"
EMB_REV = "5617a9f61b028005a4858fdac845db406aefb181"
RR_MODEL = "BAAI/bge-reranker-v2-m3"
RR_REV = "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e"
MAX_SEQ_LEN = 1024


def sha256_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def verify_sacred_files() -> dict[str, str]:
    out = {}
    for rel in ("Data/embedded_rag_chunks_bge_m3.json", "Data/seeds/embedded_rag_chunks_bge_m3.json"):
        raw = (ROOT / rel).read_bytes()
        lf_sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
        assert lf_sha == SACRED_LF_SHA, f"Sacred file tampered: {rel} -> {lf_sha}"
        out[rel] = lf_sha
    return out


# =====================================================================
# 1. Nạp dữ liệu chuẩn & mô hình
# =====================================================================
def load_old192():
    raw = json.loads((ROOT / "Data/embedded_rag_chunks_bge_m3.json").read_text(encoding="utf-8"))
    chunks, vecs = [], []
    for r in raw:
        md = ast.literal_eval(r["metadata"]) if isinstance(r["metadata"], str) else r["metadata"]
        v = json.loads(r["embedding_vector"]) if isinstance(r["embedding_vector"], str) else r["embedding_vector"]
        chunks.append({
            "chunk_id": r["chunk_id"],
            "content": r["content"],
            "section_title": md.get("section_title") or "",
            "knowledge_store": md["knowledge_store"],
            "safety_tier": md.get("safety_tier", STANDARD),
            "document_name": md.get("document_name", ""),
            "document_tag": md.get("document_tag", ""),
            "pdf_page": md.get("pdf_page"),
            "pdf_pages": [md.get("pdf_page")] if md.get("pdf_page") else [],
            "has_table": bool(md.get("has_table", False)),
            "citation": md.get("citation", ""),
        })
        vecs.append(v)
    V = np.asarray(vecs, dtype=np.float32)
    V /= np.linalg.norm(V, axis=1, keepdims=True)
    return chunks, V


def load_golden():
    golden = json.loads((ROOT / "Data/golden_dataset_v2.json").read_text(encoding="utf-8"))
    split = json.loads((ROOT / "Data/ir_pipeline_eval/20261210/final_eval/split.json").read_text(encoding="utf-8"))
    return golden, set(split["development"]), set(split["validation"])


def words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def bm25_tokens(text: str) -> list[str]:
    w = words(text)
    return w + [f"{a}_{b}" for a, b in zip(w, w[1:])]


def bigrams_set(text: str) -> set[tuple[str, str]]:
    w = words(text)
    return set(zip(w, w[1:]))


def cover_score(candidate_text: str, gold_text: str) -> float:
    cb = bigrams_set(candidate_text)
    if not cb:
        return 0.0
    return len(cb & bigrams_set(gold_text)) / len(cb)


_MODELS: dict[str, Any] = {}


def get_models():
    if not _MODELS:
        torch.set_num_threads(int(os.getenv("IR_THREADS", "6")))
        from huggingface_hub import snapshot_download
        t0 = time.perf_counter()
        emb_path = snapshot_download(EMB_MODEL, revision=EMB_REV, local_files_only=True)
        emb = SentenceTransformer(emb_path, device="cpu", local_files_only=True)
        emb.max_seq_length = MAX_SEQ_LEN
        t1 = time.perf_counter()
        rr_path = snapshot_download(RR_MODEL, revision=RR_REV, local_files_only=True)
        rr = CrossEncoder(rr_path, device=os.getenv("IR_RERANK_DEVICE", "cpu"), max_length=MAX_SEQ_LEN, local_files_only=True)
        t2 = time.perf_counter()
        tok = AutoTokenizer.from_pretrained(emb_path, local_files_only=True)
        _MODELS["emb"] = emb
        _MODELS["rr"] = rr
        _MODELS["tok"] = tok
        _MODELS["cold_start_ms"] = {
            "embedder_load_ms": round((t1 - t0) * 1000, 1),
            "reranker_load_ms": round((t2 - t1) * 1000, 1),
            "total_cold_load_ms": round((t2 - t0) * 1000, 1),
        }
    return _MODELS["emb"], _MODELS["rr"], _MODELS["tok"]


class VectorDiskCache:
    def __init__(self, name: str):
        self.path = CACHE_DIR / f"vecs_{name}.npz"
        self.store: dict[str, np.ndarray] = {}
        if self.path.exists():
            with np.load(self.path, allow_pickle=False) as z:
                self.store = {k: z[k] for k in z.files}

    def encode(self, texts: list[str], batch_size: int = 8) -> np.ndarray:
        uniq = [t for t in dict.fromkeys(texts) if sha256_str(t) not in self.store]
        if uniq:
            emb, _, _ = get_models()
            vecs = emb.encode(uniq, batch_size=batch_size, normalize_embeddings=True, show_progress_bar=False)
            for t, v in zip(uniq, vecs):
                self.store[sha256_str(t)] = np.asarray(v, dtype=np.float32)
            np.savez(self.path, **self.store)
        return np.stack([self.store[sha256_str(t)] for t in texts]).astype(np.float32)


class RerankDiskCache:
    """Chỉ dùng cho thử nghiệm chất lượng (offline). Đo latency dùng hàm riêng không cache."""

    def __init__(self):
        self.path = CACHE_DIR / "rerank_logits.json"
        self.store: dict[str, float] = (
            json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}
        )
        self.dirty = 0

    def predict_many(self, pairs_list: list[tuple[str, str]]) -> None:
        uniq: dict[str, tuple[str, str]] = {}
        for q, d in pairs_list:
            k = sha256_str(q + "\x00" + d)
            if k not in self.store and k not in uniq:
                uniq[k] = (q, d)
        if not uniq:
            return
        items = sorted(uniq.items(), key=lambda kv: len(kv[1][0]) + len(kv[1][1]))
        print(f"  [RerankCache] Scoring {len(items)} new unique pairs (global length-sorted)...", flush=True)
        _, rr, _ = get_models()
        chunk_sz = 32
        for start in range(0, len(items), chunk_sz):
            batch_items = items[start : start + chunk_sz]
            raw_pairs = [[q, d] for _, (q, d) in batch_items]
            scores = np.atleast_1d(
                rr.predict(raw_pairs, batch_size=2, activation_fn=torch.nn.Identity(), show_progress_bar=False)
            )
            for (k, _), val in zip(batch_items, scores):
                self.store[k] = float(val)
            self.dirty += len(batch_items)
            self.flush()

    def predict(self, query: str, docs: list[str]) -> list[float]:
        self.predict_many([(query, d) for d in docs])
        return [self.store[sha256_str(query + "\x00" + d)] for d in docs]

    def flush(self):
        if self.dirty > 0:
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.store), encoding="utf-8")
            os.replace(tmp, self.path)
            self.dirty = 0


# =====================================================================
# 2. Giải pháp E1: Trích xuất PDF cấu trúc (StructTree fix + Cell-Clipped Table + Heading + Token Budget)
# =====================================================================
_HEADING_RE = re.compile(
    r"^(?:Bảng\s+\d+|H[ìi]nh\s+\d+|Hộp\s+\d+|PHỤ\s+LỤC|CHƯƠNG\s+[IVX\d]+|"
    r"\d+(?:\.\d+){0,3}\.?\s+[A-ZÀ-ỸĐ]|[A-Z]\.\s+[A-ZÀ-ỸĐ])"
)
_TOC_DOTS_RE = re.compile(r"\.{5,}\s*\|?\s*\d+")
_SUSPICIOUS_PREFIX_RE = re.compile(r"(?im)(?:^|\n)\s*[-+•]?\s*(?:ác định|em xét|ử trí)\b")


def _open_verified_pdf(pdf_path: Path) -> tuple[pymupdf.Document, list[str]]:
    raw = pdf_path.read_bytes()
    doc_default = pymupdf.open(stream=raw, filetype="pdf")
    chars_default = sum(len(pg.get_text("text")) for pg in doc_default)
    doc_notree = pymupdf.open(stream=raw, filetype="pdf")
    try:
        doc_notree.xref_set_key(doc_notree.pdf_catalog(), "StructTreeRoot", "null")
        chars_notree = sum(len(pg.get_text("text")) for pg in doc_notree)
    except Exception:
        chars_notree = 0
    if chars_notree > max(chars_default * 1.25, chars_default + 1000):
        doc_default.close()
        return doc_notree, [f"recovered_broken_struct_tree:{chars_default}->{chars_notree}"]
    doc_notree.close()
    return doc_default, []


def _extract_clipped_table(page: pymupdf.Page, table) -> str:
    rows_md = []
    for row in table.rows:
        cells_txt = []
        for cell in row.cells:
            if cell is None:
                cells_txt.append("")
            else:
                txt = page.get_text("text", clip=pymupdf.Rect(cell), sort=True)
                cells_txt.append(flatten(txt).replace("|", "／"))
        if any(cells_txt):
            rows_md.append("| " + " | ".join(cells_txt) + " |")
    if len(rows_md) >= 2:
        ncols = rows_md[0].count("|") - 1
        sep = "| " + " | ".join(["---"] * max(1, ncols)) + " |"
        return rows_md[0] + "\n" + sep + "\n" + "\n".join(rows_md[1:])
    return "\n".join(rows_md)


def extract_structured_pdf_chunks(
    pdf_path: Path,
    doc_tag: str,
    doc_name: str,
    critical_pages: set[int],
    warning_pages: set[int],
    tokenizer,
    max_prose_tokens: int = 420,
    overlap_tokens: int = 50,
    max_table_tokens: int = 820,
) -> tuple[list[dict], dict]:
    source_sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
    doc, doc_warnings = _open_verified_pdf(pdf_path)

    # Ước lượng cỡ chữ thân bài (median) trên toàn tài liệu
    char_sizes = []
    for pg in doc:
        for b in pg.get_text("dict")["blocks"]:
            if b.get("type") == 0:
                for l in b["lines"]:
                    for s in l["spans"]:
                        t = s["text"].strip()
                        if t:
                            char_sizes.extend([round(s["size"], 1)] * min(len(t), 40))
    body_size = float(np.median(char_sizes)) if char_sizes else 12.0

    chunks: list[dict] = []
    current_section = doc_name
    pages_with_warnings = 0

    def tok_len(text: str) -> int:
        return len(tokenizer.encode(text, add_special_tokens=False))

    for page_no, page in enumerate(doc, start=1):
        p_warnings = list(doc_warnings)
        raw_native = normalize(page.get_text("text", sort=True))
        if _SUSPICIOUS_PREFIX_RE.search(raw_native):
            p_warnings.append("suspicious_missing_initial_glyph_review")
        tables = list(page.find_tables().tables)
        table_rects = [pymupdf.Rect(t.bbox) for t in tables]
        page_h = page.rect.height

        elements: list[tuple[float, str, str]] = []  # (y0, kind, text)
        for t, trect in zip(tables, table_rects):
            t_md = _extract_clipped_table(page, t)
            if t_md.strip():
                elements.append((round(trect.y0, 1), "table", t_md))

        for b in page.get_text("dict")["blocks"]:
            if b.get("type") != 0:
                continue
            brect = pymupdf.Rect(b["bbox"])
            if any((brect & tr).get_area() >= 0.85 * max(brect.get_area(), 1.0) for tr in table_rects):
                continue
            lines_out = []
            max_sz = 0.0
            bold_chars, total_chars = 0, 0
            for l in b["lines"]:
                ltxt = normalize("".join(s["text"] for s in l["spans"])).strip()
                if not ltxt:
                    continue
                for s in l["spans"]:
                    st = s["text"].strip()
                    if st:
                        max_sz = max(max_sz, float(s["size"]))
                        total_chars += len(st)
                        if (s["flags"] & 16) or "bold" in s["font"].lower():
                            bold_chars += len(st)
                lines_out.append(ltxt)
            if not lines_out:
                continue
            b_text = "\n".join(lines_out).strip()
            # Bỏ số trang lẻ ở header/footer
            if (brect.y0 < 45 or brect.y1 > page_h - 45) and len(b_text) <= 25 and re.fullmatch(r"[\d\s\-–/|]+", b_text):
                continue
            is_bold = total_chars > 0 and (bold_chars / total_chars) >= 0.65
            first_line = lines_out[0]
            is_heading = (
                len(b_text) <= 180
                and not b_text.endswith(".")
                and (_HEADING_RE.match(first_line) is not None or (is_bold and max_sz >= body_size + 0.4) or max_sz >= body_size + 1.8)
            )
            elements.append((round(brect.y0, 1), "heading" if is_heading else "prose", b_text))

        elements.sort(key=lambda x: x[0])
        combined_text = "\n\n".join(e[2] for e in elements)
        if raw_native.strip():
            cov = word_coverage(raw_native, combined_text)
            if cov < 0.90:
                p_warnings.append(f"low_layout_coverage={cov:.3f};retained_sorted_native")
                elements = [(0.0, "prose", raw_native)]

        # Bỏ trang mục lục dày đặc dấu chấm (..... 12)
        if len(_TOC_DOTS_RE.findall(combined_text)) >= 4:
            continue
        if p_warnings:
            pages_with_warnings += 1

        lab = label_page(page_no, critical_pages, warning_pages)
        citation = f"{doc_name}, PDF Trang {page_no}"

        prose_buf: list[str] = []
        prose_toks = 0
        sub_idx = 0

        def flush_prose():
            nonlocal prose_buf, prose_toks, sub_idx
            if not prose_buf:
                return
            txt = "\n\n".join(prose_buf).strip()
            if len(txt) >= 40:
                sub_idx += 1
                chunks.append({
                    "chunk_id": f"SPDF-{doc_tag.upper()}-P{page_no:02d}-{sub_idx:02d}",
                    "content": txt,
                    "section_title": current_section,
                    "knowledge_store": lab["knowledge_store"],
                    "safety_tier": lab["safety_tier"],
                    "document_name": doc_name,
                    "document_tag": doc_tag,
                    "pdf_page": page_no,
                    "pdf_pages": [page_no],
                    "has_table": False,
                    "citation": citation,
                    "quality_warnings": list(p_warnings),
                    "source_sha256": source_sha,
                })
            prose_buf = []
            prose_toks = 0

        for _, kind, text in elements:
            if kind == "heading":
                current_section = flatten(text).lstrip("#").strip()
                # Giữ tiêu đề đi liền với đoạn/bảng kế tiếp để không tạo orphan heading
                if prose_toks > max_prose_tokens * 0.65:
                    flush_prose()
                prose_buf.append(f"## {current_section}")
                prose_toks += tok_len(current_section) + 2
            elif kind == "table":
                # Nếu prose trước đó chỉ là 1 dòng tiêu đề bảng ("Bảng 3..."), gắn luôn vào bảng!
                caption_prefix = ""
                if prose_buf and prose_toks <= 70:
                    caption_prefix = "\n\n".join(prose_buf).strip() + "\n\n"
                    prose_buf, prose_toks = [], 0
                else:
                    flush_prose()
                full_table = caption_prefix + text
                if tok_len(full_table) <= max_table_tokens:
                    sub_idx += 1
                    chunks.append({
                        "chunk_id": f"SPDF-{doc_tag.upper()}-P{page_no:02d}-{sub_idx:02d}",
                        "content": full_table.strip(),
                        "section_title": current_section,
                        "knowledge_store": lab["knowledge_store"],
                        "safety_tier": lab["safety_tier"],
                        "document_name": doc_name,
                        "document_tag": doc_tag,
                        "pdf_page": page_no,
                        "pdf_pages": [page_no],
                        "has_table": True,
                        "citation": citation,
                        "quality_warnings": list(p_warnings),
                        "source_sha256": source_sha,
                    })
                else:
                    # Chia bảng lớn theo nhóm hàng nhưng LẶP LẠI caption + dòng header bảng
                    t_lines = text.splitlines()
                    header_lines = t_lines[:2] if len(t_lines) >= 2 and "---" in t_lines[1] else t_lines[:1]
                    body_lines = t_lines[len(header_lines):]
                    header_block = caption_prefix + "\n".join(header_lines)
                    base_toks = tok_len(header_block)
                    cur_rows, cur_t = [], base_toks
                    for rline in body_lines:
                        rt = tok_len(rline)
                        if cur_rows and cur_t + rt > max_table_tokens:
                            sub_idx += 1
                            chunks.append({
                                "chunk_id": f"SPDF-{doc_tag.upper()}-P{page_no:02d}-{sub_idx:02d}",
                                "content": (header_block + "\n" + "\n".join(cur_rows)).strip(),
                                "section_title": current_section,
                                "knowledge_store": lab["knowledge_store"],
                                "safety_tier": lab["safety_tier"],
                                "document_name": doc_name,
                                "document_tag": doc_tag,
                                "pdf_page": page_no,
                                "pdf_pages": [page_no],
                                "has_table": True,
                                "citation": citation,
                                "quality_warnings": list(p_warnings),
                                "source_sha256": source_sha,
                            })
                            cur_rows, cur_t = [rline], base_toks + rt
                        else:
                            cur_rows.append(rline)
                            cur_t += rt
                    if cur_rows:
                        sub_idx += 1
                        chunks.append({
                            "chunk_id": f"SPDF-{doc_tag.upper()}-P{page_no:02d}-{sub_idx:02d}",
                            "content": (header_block + "\n" + "\n".join(cur_rows)).strip(),
                            "section_title": current_section,
                            "knowledge_store": lab["knowledge_store"],
                            "safety_tier": lab["safety_tier"],
                            "document_name": doc_name,
                            "document_tag": doc_tag,
                            "pdf_page": page_no,
                            "pdf_pages": [page_no],
                            "has_table": True,
                            "citation": citation,
                            "quality_warnings": list(p_warnings),
                            "source_sha256": source_sha,
                        })
            else:
                # Tách đoạn dài theo câu hoàn chỉnh nếu vượt ngân sách token
                units = [u.strip() for u in re.split(r"(?<=[.;!?])\s+(?=[A-ZÀ-ỸĐ\-+•✓\d])", text) if u.strip()]
                for u in units:
                    ut = tok_len(u)
                    if prose_buf and prose_toks + ut > max_prose_tokens:
                        tail = prose_buf[-1]
                        flush_prose()
                        if tok_len(tail) <= overlap_tokens and not tail.startswith("## "):
                            prose_buf = [tail]
                            prose_toks = tok_len(tail)
                    prose_buf.append(u)
                    prose_toks += ut
        flush_prose()

    total_pages = len(doc)
    doc.close()
    tok_counts = [tok_len(c["content"]) for c in chunks]
    stats = {
        "doc_tag": doc_tag,
        "source_sha256": source_sha,
        "total_pages": total_pages,
        "chunks": len(chunks),
        "pages_with_warnings": pages_with_warnings,
        "tokens_mean": round(float(np.mean(tok_counts)), 1) if tok_counts else 0,
        "tokens_p50": round(float(np.median(tok_counts)), 1) if tok_counts else 0,
        "tokens_p95": round(float(np.percentile(tok_counts, 95)), 1) if tok_counts else 0,
        "tokens_max": int(max(tok_counts)) if tok_counts else 0,
        "tokens_over_1024": int(sum(1 for x in tok_counts if x > 1024)),
    }
    return chunks, stats


# =====================================================================
# 3. Giải pháp E7: Structure-Aware Store Suggester (có lưu căn cứ để duyệt)
# =====================================================================
_HEADING_K1 = [
    "đợt cấp", "cơn kịch phát", "cơn bùng phát", "cấp cứu", "đe dọa tính mạng",
    "nguy cơ tử vong", "tử vong do hen", "saba đơn trị", "liều tối đa",
]
_BODY_STRONG_K1 = [
    "gọi 115", "cấp cứu ngay", "khoa cấp cứu", "đe dọa tính mạng", "ngực im lặng",
    "lồng ngực im lặng", "tím tái", "ngủ gà", "lơ mơ", "nói từng từ", "spo2 < 90",
    "spo2 dưới 90", "pef < 60", "pef dưới 60", "đặt nội khí quản", "nhập icu",
    "tử vong do hen", "tối đa 12 nhát", "tối đa 72 mcg",
]
_DUAL_PLAN_CUES = ["vùng xanh", "vùng vàng", "vùng đỏ", "kế hoạch hành động"]
_HEADING_K2 = [
    "điều trị duy trì", "điều chỉnh điều trị", "giảm bậc", "kiểm soát triệu chứng",
    "kỹ thuật hít", "dụng cụ hít", "buồng đệm", "không dùng thuốc", "phụ nữ có thai",
    "chẩn đoán", "xuất viện", "bệnh đồng mắc",
]
_BODY_K2 = [
    "thuốc duy trì", "điều trị duy trì", "giảm bậc", "ngưng hoàn toàn ics",
    "súc miệng", "buồng đệm", "kỹ thuật hít", "tái khám", "vắc xin", "khói thuốc",
    "mang thai", "4 tuần qua", "kiểm soát tốt",
]


def suggest_store_structured(chunk: dict) -> dict:
    """Đề xuất nhãn kho dựa trên cấu trúc tiêu đề + tín hiệu cờ đỏ lâm sàng (không bê nguyên QueryRouter)."""
    h = (chunk.get("section_title") or "").lower()
    b = (chunk.get("content") or "").lower()

    h_k1 = [kw for kw in _HEADING_K1 if kw in h]
    h_k2 = [kw for kw in _HEADING_K2 if kw in h]
    b_k1 = [kw for kw in _BODY_STRONG_K1 if kw in b]
    b_k2 = [kw for kw in _BODY_K2 if kw in b]
    dual = [kw for kw in _DUAL_PLAN_CUES if kw in (h + " " + b)]

    # Kế hoạch hành động 3 vùng (Xanh/Vàng/Đỏ) hoặc bảng liều tối đa vừa duy trì vừa giới hạn quá liều -> ALL
    if len(dual) >= 2 or (h_k1 and h_k2):
        return {
            "knowledge_store": "ALL",
            "safety_tier": HIGH_RISK,
            "method_version": "struct_suggester_v1",
            "rationale": f"Tài liệu giao thoa xử trí đợt cấp & chăm sóc kế hoạch hành động ({', '.join((dual + h_k1 + h_k2)[:4])})",
        }
    # Đề mục thuộc chương đợt cấp/cấp cứu hoặc có ít nhất 2 dấu hiệu cờ đỏ sinh tồn mạnh
    if h_k1 and not h_k2:
        # Ngoại lệ: đoạn bàn về xuất viện/theo dõi sau đợt cấp thuộc chăm sóc sau xuất viện -> ALL để cả 2 kho đều thấy
        if "xuất viện" in (h + " " + b) or "sau đợt" in h:
            return {
                "knowledge_store": "ALL",
                "safety_tier": HIGH_RISK,
                "method_version": "struct_suggester_v1",
                "rationale": f"Hướng dẫn chuyển tiếp sau đợt cấp/xuất viện ({', '.join(h_k1[:2])})",
            }
        return {
            "knowledge_store": KHO_1,
            "safety_tier": CRITICAL if b_k1 else HIGH_RISK,
            "method_version": "struct_suggester_v1",
            "rationale": f"Tiêu đề mục cấp cứu/đợt cấp: {', '.join(h_k1[:3])}" + (f"; cờ đỏ: {', '.join(b_k1[:3])}" if b_k1 else ""),
        }
    if len(b_k1) >= 2 and len(b_k1) > len(b_k2):
        return {
            "knowledge_store": KHO_1,
            "safety_tier": CRITICAL,
            "method_version": "struct_suggester_v1",
            "rationale": f"Nhiều dấu hiệu cờ đỏ cấp cứu trực tiếp: {', '.join(b_k1[:4])}",
        }
    if len(b_k1) == 1 and b_k2:
        # Vừa chăm sóc duy trì vừa có 1 cảnh báo giới hạn an toàn (vd Bảng 12 liều tối đa formoterol) -> ALL
        return {
            "knowledge_store": "ALL",
            "safety_tier": HIGH_RISK,
            "method_version": "struct_suggester_v1",
            "rationale": f"Đoạn chăm sóc có kèm ngưỡng cảnh báo ({b_k1[0]} + {', '.join(b_k2[:2])})",
        }
    return {
        "knowledge_store": KHO_2,
        "safety_tier": STANDARD,
        "method_version": "struct_suggester_v1",
        "rationale": f"Chăm sóc/theo dõi thường quy" + (f" ({', '.join((h_k2 + b_k2)[:3])})" if (h_k2 or b_k2) else ""),
    }


def suggest_store_legacy_router(chunk: dict) -> str:
    return QueryRouter.route_query_store((chunk.get("section_title") or "") + "\n" + chunk["content"])


# =====================================================================
# 4. Động cơ truy xuất linh hoạt cho tất cả cấu hình (rerank_k <= 15)
# =====================================================================
def contextual_text(c: dict) -> str:
    doc = c.get("document_name") or c.get("document_tag") or ""
    sec = c.get("section_title") or ""
    pg = c.get("pdf_page") or ""
    return f"Tài liệu: {doc} | Mục: {sec} | Trang {pg}\n{c['content']}"


@dataclass
class ExpSpec:
    exp_id: str
    title: str
    candidate_k: int = 15
    rerank_k: int = 15
    routing: str = "hard"         # hard | none | soft
    soft_prior: float = 0.08      # cộng nhẹ ở stage-1 cho kho khớp QueryRouter
    fusion: str = "rrf"           # rrf | cc (Convex Combination)
    rrf_k: int = 60
    cc_alpha: float = 0.65        # alpha * dense + (1 - alpha) * bm25
    ctx_bm25: bool = False
    ctx_dense: bool = False
    ctx_rerank: bool = False
    doc2query_bm25: bool = False
    hype_dense: bool = False
    hype_min_cos: float = 0.55
    hype_weight: float = 0.35
    ce_interp: float = 0.0        # (1 - lambda)*sigmoid(CE) + lambda*norm_stage1
    use_reranker: bool = True


class IndexedCorpus:
    def __init__(
        self,
        name: str,
        chunks: list[dict],
        base_vecs: np.ndarray,
        ctx_vecs: np.ndarray | None = None,
        hype_map: dict[str, list[str]] | None = None,
        hype_vecs_info: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
    ):
        self.name = name
        self.chunks = chunks
        self.base_vecs = base_vecs
        self.ctx_vecs = ctx_vecs
        self.hype_map = hype_map or {}
        # hype_vecs_info = (q_vecs, parent_idx, self_cos)
        self.hype_vecs_info = hype_vecs_info
        self._bm25_cache: dict[tuple[bool, bool, str], tuple[np.ndarray, BM25Okapi]] = {}

    def get_store_pool(self, store: str, ctx_bm25: bool, d2q_bm25: bool) -> tuple[np.ndarray, BM25Okapi]:
        key = (ctx_bm25, d2q_bm25, store)
        if key not in self._bm25_cache:
            ids = np.array([
                i for i, c in enumerate(self.chunks)
                if store == "ALL" or c["knowledge_store"] in (store, "ALL")
            ], dtype=int)
            docs_tok = []
            for i in ids:
                c = self.chunks[i]
                txt = contextual_text(c) if ctx_bm25 else (c["content"] + " " + (c.get("section_title") or ""))
                if d2q_bm25 and c["chunk_id"] in self.hype_map:
                    qs = self.hype_map[c["chunk_id"]]
                    if qs:
                        txt = txt + "\n" + " ".join(qs)
                docs_tok.append(bm25_tokens(txt))
            self._bm25_cache[key] = (ids, BM25Okapi(docs_tok))
        return self._bm25_cache[key]


def _minmax(arr: np.ndarray) -> np.ndarray:
    if len(arr) == 0:
        return arr
    lo, hi = float(arr.min()), float(arr.max())
    if hi <= lo + 1e-12:
        return np.zeros_like(arr, dtype=np.float32)
    return ((arr - lo) / (hi - lo)).astype(np.float32)


def run_single_query(
    ic: IndexedCorpus,
    query: str,
    qvec: np.ndarray,
    routed_store: str,
    spec: ExpSpec,
    rr_cache: RerankDiskCache | None,
) -> tuple[list[int], list[int]]:
    pool_store = routed_store if (spec.routing == "hard" and routed_store in (KHO_1, KHO_2)) else "ALL"
    ids, bm25 = ic.get_store_pool(pool_store, spec.ctx_bm25, spec.doc2query_bm25)
    if len(ids) == 0:
        return [], []

    V = ic.ctx_vecs if (spec.ctx_dense and ic.ctx_vecs is not None) else ic.base_vecs
    ds_all = V[ids] @ qvec
    bs_all = np.asarray(bm25.get_scores(bm25_tokens(query)), dtype=np.float32)

    dense_top_local = np.argsort(-ds_all, kind="stable")[: spec.candidate_k]
    bm25_top_local = [j for j in np.argsort(-bs_all, kind="stable")[: spec.candidate_k] if bs_all[j] > 0]

    hype_parent_scores: dict[int, float] = {}
    hype_ranked_parents: list[int] = []
    if spec.hype_dense and ic.hype_vecs_info is not None:
        hq_vecs, hq_parents, hq_selfcos = ic.hype_vecs_info
        mask = (hq_selfcos >= spec.hype_min_cos) & np.isin(hq_parents, ids)
        valid_idx = np.flatnonzero(mask)
        if len(valid_idx) > 0:
            hscores = hq_vecs[valid_idx] @ qvec
            for j in np.argsort(-hscores, kind="stable"):
                p = int(hq_parents[valid_idx[j]])
                if p not in hype_parent_scores:
                    hype_parent_scores[p] = float(hscores[j])
                    hype_ranked_parents.append(p)
                    if len(hype_ranked_parents) >= spec.candidate_k:
                        break

    stage1: dict[int, float] = {}
    if spec.fusion == "rrf":
        for r, loc_j in enumerate(dense_top_local, 1):
            gid = int(ids[loc_j])
            stage1[gid] = stage1.get(gid, 0.0) + 1.0 / (spec.rrf_k + r)
        for r, loc_j in enumerate(bm25_top_local, 1):
            gid = int(ids[loc_j])
            stage1[gid] = stage1.get(gid, 0.0) + 1.0 / (spec.rrf_k + r)
        if spec.hype_dense and hype_ranked_parents:
            for r, gid in enumerate(hype_ranked_parents, 1):
                stage1[gid] = stage1.get(gid, 0.0) + spec.hype_weight / (spec.rrf_k + r)
    else:
        # Convex Combination (Bruch et al., ACM TOIS 2023) trên tập ứng viên hợp nhất
        union_local = sorted(set(dense_top_local.tolist()) | set(bm25_top_local))
        if not union_local:
            return [], []
        ds_norm = _minmax(ds_all[union_local])
        bs_norm = _minmax(bs_all[union_local])
        for idx_u, loc_j in enumerate(union_local):
            gid = int(ids[loc_j])
            stage1[gid] = float(spec.cc_alpha * ds_norm[idx_u] + (1.0 - spec.cc_alpha) * bs_norm[idx_u])
        if spec.hype_dense and hype_parent_scores:
            all_gids = set(stage1) | set(hype_parent_scores)
            hv = np.array([hype_parent_scores.get(g, min(hype_parent_scores.values())) for g in all_gids], dtype=np.float32)
            hv_n = _minmax(hv)
            for g, hn in zip(all_gids, hv_n):
                stage1[g] = stage1.get(g, 0.0) + spec.hype_weight * float(hn)

    if spec.routing == "soft" and routed_store in (KHO_1, KHO_2) and spec.soft_prior > 0:
        scale = (1.0 / (spec.rrf_k + 1)) if spec.fusion == "rrf" else 1.0
        bonus = spec.soft_prior * scale
        for gid in stage1:
            if ic.chunks[gid]["knowledge_store"] in (routed_store, "ALL"):
                stage1[gid] += bonus

    cands = sorted(stage1, key=lambda g: (-stage1[g], g))[: spec.rerank_k]
    if not cands or not spec.use_reranker or spec.rerank_k == 0:
        return cands, cands[:5]

    rr_docs = [contextual_text(ic.chunks[g]) if spec.ctx_rerank else ic.chunks[g]["content"] for g in cands]
    if rr_cache is not None:
        logits = rr_cache.predict(query, rr_docs)
    else:
        _, rr, _ = get_models()
        order = sorted(range(len(rr_docs)), key=lambda i: len(rr_docs[i]))
        pairs = [[query, rr_docs[i]] for i in order]
        raw_s = np.atleast_1d(rr.predict(pairs, batch_size=4, activation_fn=torch.nn.Identity(), show_progress_bar=False))
        logits = [0.0] * len(rr_docs)
        for pos, val in zip(order, raw_s):
            logits[pos] = float(val)

    if spec.ce_interp <= 0.0:
        ranked = [cands[i] for i in sorted(range(len(cands)), key=lambda i: (-logits[i], cands[i]))]
    else:
        # Calibrated Score Interpolation: (1 - lambda) * sigmoid(logit) + lambda * minmax(stage1)
        probs = np.array([1.0 / (1.0 + math.exp(-max(-30.0, min(30.0, x)))) for x in logits], dtype=np.float32)
        s1_arr = _minmax(np.array([stage1[g] for g in cands], dtype=np.float32))
        final_s = (1.0 - spec.ce_interp) * probs + spec.ce_interp * s1_arr
        ranked = [cands[i] for i in sorted(range(len(cands)), key=lambda i: (-float(final_s[i]), cands[i]))]
    return cands, ranked[:5]


def eval_experiment(
    ic: IndexedCorpus,
    spec: ExpSpec,
    golden: list[dict],
    dev_ids: set[str],
    qvecs: np.ndarray,
    old192_text_by_id: dict[str, str],
    rr_cache: RerankDiskCache,
    exact_id_possible: bool = True,
) -> dict:
    assert spec.rerank_k <= 15, f"Ngân sách rerank vượt 15: {spec.rerank_k}"
    router = QueryRouter()
    # Pre-collect all candidate pairs across all 50 queries for global length-sorted batching
    if spec.use_reranker and spec.rerank_k > 0:
        no_rr_spec = ExpSpec(**{**asdict(spec), "use_reranker": False})
        needed_pairs: list[tuple[str, str]] = []
        for q, qv in zip(golden, qvecs):
            routed = router.route_query_store(q["patient_query"])
            cands_pre, _ = run_single_query(ic, q["patient_query"], qv, routed, no_rr_spec, None)
            for g in cands_pre:
                doc_txt = contextual_text(ic.chunks[g]) if spec.ctx_rerank else ic.chunks[g]["content"]
                needed_pairs.append((q["patient_query"], doc_txt))
        rr_cache.predict_many(needed_pairs)

    rows = []
    for q, qv in zip(golden, qvecs):
        routed = router.route_query_store(q["patient_query"])
        cands, top5 = run_single_query(ic, q["patient_query"], qv, routed, spec, rr_cache)
        gold_ids = set(q["ground_truth_chunk_ids"])
        gold_texts = [old192_text_by_id[gid] for gid in q["ground_truth_chunk_ids"] if gid in old192_text_by_id]

        def is_rel_cover(idx: int) -> bool:
            return any(cover_score(ic.chunks[idx]["content"], gt) >= 0.5 for gt in gold_texts)

        def is_rel_exact(idx: int) -> bool:
            return ic.chunks[idx]["chunk_id"] in gold_ids

        rank_cov = next((r for r, i in enumerate(top5, 1) if is_rel_cover(i)), None)
        cand_cov = any(is_rel_cover(i) for i in cands)
        row = {
            "id": q["test_case_id"],
            "split": "development" if q["test_case_id"] in dev_ids else "validation",
            "routed_store": routed,
            "n_candidates": len(cands),
            "rank_cover": rank_cov,
            "cand_cover": cand_cov,
            "top5_ids": [ic.chunks[i]["chunk_id"] for i in top5],
        }
        if exact_id_possible:
            row["rank_exact"] = next((r for r, i in enumerate(top5, 1) if is_rel_exact(i)), None)
            row["cand_exact"] = any(is_rel_exact(i) for i in cands)
        rows.append(row)
    rr_cache.flush()

    def agg(sub: list[dict], key_r: str = "rank_cover", key_c: str = "cand_cover") -> dict:
        n = len(sub)
        return {
            "n": n,
            "hit@1": round(sum(1 for r in sub if r[key_r] == 1) / n, 5),
            "hit@3": round(sum(1 for r in sub if r[key_r] and r[key_r] <= 3) / n, 5),
            "hit@5": round(sum(1 for r in sub if r[key_r] and r[key_r] <= 5) / n, 5),
            "mrr@5": round(sum(1.0 / r[key_r] for r in sub if r[key_r] and r[key_r] <= 5) / n, 5),
            "candidate_hit": round(sum(1 for r in sub if r[key_c]) / n, 5),
        }

    res = {
        "exp_id": spec.exp_id,
        "title": spec.title,
        "corpus": ic.name,
        "spec": asdict(spec),
        "development": agg([r for r in rows if r["split"] == "development"]),
        "validation": agg([r for r in rows if r["split"] == "validation"]),
        "all50": agg(rows),
        "per_query": rows,
    }
    if exact_id_possible:
        res["exact_id_all50"] = agg(rows, "rank_exact", "cand_exact")
    return res


def diff_vs_baseline(base_res: dict, new_res: dict) -> dict:
    bmap = {r["id"]: r for r in base_res["per_query"]}
    nmap = {r["id"]: r for r in new_res["per_query"]}
    gained5, lost5, gained1, lost1 = [], [], [], []
    for qid, nr in nmap.items():
        br = bmap[qid]
        b5 = br["rank_cover"] is not None and br["rank_cover"] <= 5
        n5 = nr["rank_cover"] is not None and nr["rank_cover"] <= 5
        if n5 and not b5:
            gained5.append(qid)
        elif b5 and not n5:
            lost5.append(qid)
        if nr["rank_cover"] == 1 and br["rank_cover"] != 1:
            gained1.append(qid)
        elif br["rank_cover"] == 1 and nr["rank_cover"] != 1:
            lost1.append(qid)
    return {
        "hit5_gained": gained5,
        "hit5_lost": lost5,
        "hit1_gained": gained1,
        "hit1_lost": lost1,
        "tc09_rank": nmap["TC09"]["rank_cover"],
    }


def measure_latency_interleaved(
    configs: list[tuple[str, IndexedCorpus, ExpSpec, bool]],
    queries: list[str],
    n_passes: int = 3,
) -> dict:
    """Đo latency thực trên CPU (warm model, KHÔNG dùng cache vector/rerank, 3 lượt xen kẽ)."""
    emb, rr, _ = get_models()
    router = QueryRouter()
    # Warm-up
    _ = emb.encode(queries[0], normalize_embeddings=True, show_progress_bar=False)
    _ = rr.predict([[queries[0], "Súc miệng sau khi dùng thuốc hít corticoid."]], batch_size=1, show_progress_bar=False)

    records: dict[str, dict[str, list[float]]] = {
        label: {"embed_ms": [], "retrieve_ms": [], "fusion_ms": [], "rerank_ms": [], "total_ms": []}
        for label, _, _, _ in configs
    }

    for p in range(n_passes):
        # Đảo thứ tự cấu hình ở lượt lẻ để triệt tiêu thiên lệch cache CPU
        order_cfgs = configs if (p % 2 == 0) else list(reversed(configs))
        for q in queries:
            for label, ic, spec, sort_by_len in order_cfgs:
                t0 = time.perf_counter()
                qv = np.asarray(
                    emb.encode(q, batch_size=1, normalize_embeddings=True, show_progress_bar=False),
                    dtype=np.float32,
                )
                t1 = time.perf_counter()

                routed = router.route_query_store(q)
                pool_store = routed if (spec.routing == "hard" and routed in (KHO_1, KHO_2)) else "ALL"
                ids, bm25 = ic.get_store_pool(pool_store, spec.ctx_bm25, spec.doc2query_bm25)
                V = ic.ctx_vecs if (spec.ctx_dense and ic.ctx_vecs is not None) else ic.base_vecs
                ds_all = V[ids] @ qv
                bs_all = np.asarray(bm25.get_scores(bm25_tokens(q)), dtype=np.float32)
                dense_top_local = np.argsort(-ds_all, kind="stable")[: spec.candidate_k]
                bm25_top_local = [j for j in np.argsort(-bs_all, kind="stable")[: spec.candidate_k] if bs_all[j] > 0]
                t2 = time.perf_counter()

                stage1: dict[int, float] = {}
                if spec.fusion == "rrf":
                    for r, loc_j in enumerate(dense_top_local, 1):
                        gid = int(ids[loc_j])
                        stage1[gid] = stage1.get(gid, 0.0) + 1.0 / (spec.rrf_k + r)
                    for r, loc_j in enumerate(bm25_top_local, 1):
                        gid = int(ids[loc_j])
                        stage1[gid] = stage1.get(gid, 0.0) + 1.0 / (spec.rrf_k + r)
                else:
                    union_local = sorted(set(dense_top_local.tolist()) | set(bm25_top_local))
                    ds_n = _minmax(ds_all[union_local])
                    bs_n = _minmax(bs_all[union_local])
                    for idx_u, loc_j in enumerate(union_local):
                        stage1[int(ids[loc_j])] = float(spec.cc_alpha * ds_n[idx_u] + (1.0 - spec.cc_alpha) * bs_n[idx_u])
                if spec.routing == "soft" and routed in (KHO_1, KHO_2) and spec.soft_prior > 0:
                    scale = (1.0 / (spec.rrf_k + 1)) if spec.fusion == "rrf" else 1.0
                    for gid in stage1:
                        if ic.chunks[gid]["knowledge_store"] in (routed, "ALL"):
                            stage1[gid] += spec.soft_prior * scale
                cands = sorted(stage1, key=lambda g: (-stage1[g], g))[: spec.rerank_k]
                t3 = time.perf_counter()

                if cands and spec.use_reranker and spec.rerank_k > 0:
                    docs = [contextual_text(ic.chunks[g]) if spec.ctx_rerank else ic.chunks[g]["content"] for g in cands]
                    if sort_by_len:
                        ord_i = sorted(range(len(docs)), key=lambda i: len(docs[i]))
                        pairs = [[q, docs[i]] for i in ord_i]
                        _ = rr.predict(pairs, batch_size=4, activation_fn=torch.nn.Identity(), show_progress_bar=False)
                    else:
                        pairs = [[q, d] for d in docs]
                        _ = rr.predict(pairs, batch_size=4, show_progress_bar=False)
                t4 = time.perf_counter()

                rec = records[label]
                rec["embed_ms"].append((t1 - t0) * 1000)
                rec["retrieve_ms"].append((t2 - t1) * 1000)
                rec["fusion_ms"].append((t3 - t2) * 1000)
                rec["rerank_ms"].append((t4 - t3) * 1000)
                rec["total_ms"].append((t4 - t0) * 1000)

    summary = {"cold_start": _MODELS.get("cold_start_ms", {}), "n_passes": n_passes, "queries_per_pass": len(queries), "configs": {}}
    for label, rec in records.items():
        summary["configs"][label] = {
            "samples": len(rec["total_ms"]),
            **{
                stage: {
                    "mean": round(float(np.mean(vals)), 2),
                    "p50": round(float(np.percentile(vals, 50)), 2),
                    "p95": round(float(np.percentile(vals, 95)), 2),
                }
                for stage, vals in rec.items()
            },
        }
    return summary


def pr(res: dict, base: dict | None = None):
    a = res["all50"]
    d = res["development"]
    v = res["validation"]
    line = (
        f"[{res['exp_id']:14s}] {res['corpus']:14s} | "
        f"ALL50 H@1={a['hit@1']*100:5.1f}% H@3={a['hit@3']*100:5.1f}% H@5={a['hit@5']*100:5.1f}% "
        f"MRR={a['mrr@5']:.5f} Cand={a['candidate_hit']*100:5.1f}% | "
        f"DEV H@5={d['hit@5']*100:5.1f}% MRR={d['mrr@5']:.4f} | "
        f"VAL H@5={v['hit@5']*100:5.1f}% MRR={v['mrr@5']:.4f}"
    )
    if base is not None:
        df = diff_vs_baseline(base, res)
        line += f" | +H5:{df['hit5_gained']} -H5:{df['hit5_lost']} TC09={df['tc09_rank']}"
    print(line, flush=True)


def main():
    stage = sys.argv[1] if len(sys.argv) > 1 else "quality"
    sacred_before = verify_sacred_files()
    print("Sacred SHA-256 verified BEFORE:", sacred_before, flush=True)

    old_chunks, old_vecs = load_old192()
    old_text_by_id = {c["chunk_id"]: c["content"] for c in old_chunks}
    golden, dev_ids, val_ids = load_golden()
    _, _, tok = get_models()

    vec_cache = VectorDiskCache("bge_m3_v1")
    rr_cache = RerankDiskCache()
    qvecs = vec_cache.encode([q["patient_query"] for q in golden], batch_size=8)

    # Nạp HyPE questions cho old192
    hype_raw = json.loads((ROOT / "Data/hype_questions.json").read_text(encoding="utf-8"))
    hype_map = {it["chunk_id"]: it.get("questions", []) for it in hype_raw["items"] if it.get("questions")}
    hq_texts, hq_parents = [], []
    id_to_idx = {c["chunk_id"]: i for i, c in enumerate(old_chunks)}
    for cid, qs in hype_map.items():
        if cid in id_to_idx:
            for qtext in qs:
                hq_texts.append(qtext)
                hq_parents.append(id_to_idx[cid])
    hq_vecs = vec_cache.encode(hq_texts, batch_size=16)
    hq_parents_arr = np.array(hq_parents, dtype=np.int32)
    hq_selfcos = np.sum(hq_vecs * old_vecs[hq_parents_arr], axis=1)

    old_ctx_vecs = vec_cache.encode([contextual_text(c) for c in old_chunks], batch_size=8)
    ic_old = IndexedCorpus(
        "old192", old_chunks, old_vecs, ctx_vecs=old_ctx_vecs,
        hype_map=hype_map, hype_vecs_info=(hq_vecs, hq_parents_arr, hq_selfcos),
    )

    if stage == "latency":
        # Đo latency thực tế 3 lượt xen kẽ x 50 câu trên CPU
        best_spec_15 = ExpSpec(
            "BEST_15", "Best config rerank_k=15",
            candidate_k=15, rerank_k=15, routing="soft", soft_prior=0.08,
            fusion="cc", cc_alpha=0.65, ctx_bm25=True, ctx_rerank=True, ce_interp=0.20,
        )
        best_spec_10 = ExpSpec(
            "BEST_10", "Best config rerank_k=10",
            candidate_k=15, rerank_k=10, routing="soft", soft_prior=0.08,
            fusion="cc", cc_alpha=0.65, ctx_bm25=True, ctx_rerank=True, ce_interp=0.20,
        )
        best_spec_5 = ExpSpec(
            "BEST_5", "Best config rerank_k=5",
            candidate_k=15, rerank_k=5, routing="soft", soft_prior=0.08,
            fusion="cc", cc_alpha=0.65, ctx_bm25=True, ctx_rerank=True, ce_interp=0.20,
        )
        base_spec = ExpSpec("B0_15", "Baseline15", candidate_k=15, rerank_k=15)
        lat = measure_latency_interleaved(
            [
                ("baseline15_unsorted", ic_old, base_spec, False),
                ("proposed_rerank15_sorted", ic_old, best_spec_15, True),
                ("proposed_rerank10_sorted", ic_old, best_spec_10, True),
                ("proposed_rerank5_sorted", ic_old, best_spec_5, True),
            ],
            [q["patient_query"] for q in golden],
            n_passes=3,
        )
        (OUT_DIR / "latency_benchmark.json").write_text(json.dumps(lat, indent=2, ensure_ascii=False), encoding="utf-8")
        print(json.dumps(lat, indent=2, ensure_ascii=False), flush=True)
        verify_sacred_files()
        return

    all_results: dict[str, Any] = (
        json.loads((OUT_DIR / "experiments_full_per_query.json").read_text(encoding="utf-8"))
        if (OUT_DIR / "experiments_full_per_query.json").exists()
        else {}
    )

    # ---------------- B0: Tái lập Baseline ----------------
    print("\n=== B0: TÁI LẬP BASELINE ===", flush=True)
    b0 = eval_experiment(ic_old, ExpSpec("B0_router", "Baseline 192 + Router + RRF + Rerank15"), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
    b0_all = eval_experiment(ic_old, ExpSpec("B0_no_router", "Baseline 192 + ALL + RRF + Rerank15", routing="none"), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
    pr(b0)
    pr(b0_all, b0)
    all_results["B0_router"] = b0
    all_results["B0_no_router"] = b0_all

    if stage in ("quality", "old192_fast"):
        # ---------------- E2 (non-rerank-text variants first) ----------------
        print("\n=== E2a/E2_dense: CONTEXTUAL BM25 & CONTEXTUAL DENSE (Anthropic 2024) ===", flush=True)
        for eid, title, cb, cd in [
            ("E2a_ctx_bm25", "Contextual BM25 only (keep 192 vectors)", True, False),
            ("E2_ctx_bm25_dense", "Contextual BM25 + Contextual Dense (raw rerank)", True, True),
        ]:
            r = eval_experiment(ic_old, ExpSpec(eid, title, ctx_bm25=cb, ctx_dense=cd, ctx_rerank=False), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
            pr(r, b0)
            all_results[eid] = r

        # ---------------- E3: Hypothetical Patient Questions (Doc2Query-- / HyPE) ----------------
        print("\n=== E3: HYPOTHETICAL PATIENT QUESTION INDEXING (Doc2Query-- / HyPE) ===", flush=True)
        e3a = eval_experiment(ic_old, ExpSpec("E3a_d2q_bm25", "Doc2Query Patient Questions in BM25", doc2query_bm25=True), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
        pr(e3a, b0)
        all_results["E3a_d2q_bm25"] = e3a

        for tau in (0.0, 0.60):
            eid = f"E3b_hype_t{int(tau*100)}"
            r = eval_experiment(ic_old, ExpSpec(eid, f"HyPE Dense Question Matching (min_cos={tau})", hype_dense=True, hype_min_cos=tau, hype_weight=0.5), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
            pr(r, b0)
            all_results[eid] = r

        # ---------------- E4: Convex Combination vs RRF (Bruch et al. TOIS 2023) ----------------
        print("\n=== E4: CONVEX COMBINATION FUSION VS RRF (Bruch et al. 2023) ===", flush=True)
        e4_rrf20 = eval_experiment(ic_old, ExpSpec("E4a_rrf20", "RRF k=20", rrf_k=20), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
        pr(e4_rrf20, b0)
        all_results["E4a_rrf20"] = e4_rrf20
        for alpha in (0.50, 0.65, 0.75):
            eid = f"E4b_cc_{int(alpha*100)}"
            r = eval_experiment(ic_old, ExpSpec(eid, f"Convex Combination alpha={alpha}", fusion="cc", cc_alpha=alpha), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
            pr(r, b0)
            all_results[eid] = r

        # ---------------- E5: Cross-Encoder + Stage-1 Score Interpolation ----------------
        print("\n=== E5: CROSS-ENCODER SCORE INTERPOLATION AT RERANK_K=15 ===", flush=True)
        for lam in (0.15, 0.25, 0.35):
            eid = f"E5_interp_{int(lam*100)}"
            r = eval_experiment(ic_old, ExpSpec(eid, f"Sigmoid CE + Stage1 Interpolation lambda={lam}", ce_interp=lam), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
            pr(r, b0)
            all_results[eid] = r

        # ---------------- E6: Soft Store Boosting vs Hard Pre-Filtering ----------------
        print("\n=== E6: SOFT STORE BOOSTING VS HARD FILTERING ===", flush=True)
        for prior in (0.05, 0.10):
            eid = f"E6_soft_{int(prior*100)}"
            r = eval_experiment(ic_old, ExpSpec(eid, f"Soft Store Prior bonus={prior}", routing="soft", soft_prior=prior), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
            pr(r, b0)
            all_results[eid] = r

        # ---------------- E7: Structure-Aware Store Suggester vs Legacy Router Auto-Labeler ----------------
        print("\n=== E7: AUTO STORE SUGGESTER & TC09 REGRESSION ===", flush=True)
        chunks_legacy_lbl = [{**c, "knowledge_store": suggest_store_legacy_router(c)} for c in old_chunks]
        ic_legacy_lbl = IndexedCorpus("old192_legacy_auto", chunks_legacy_lbl, old_vecs, ctx_vecs=old_ctx_vecs)
        e7a = eval_experiment(ic_legacy_lbl, ExpSpec("E7a_router_lbl", "Auto-label with Legacy QueryRouter (hard)"), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
        pr(e7a, b0)
        all_results["E7a_router_lbl"] = e7a

        suggestions = [suggest_store_structured(c) for c in old_chunks]
        chunks_struct_lbl = [{**c, "knowledge_store": s["knowledge_store"]} for c, s in zip(old_chunks, suggestions)]
        ic_struct_lbl = IndexedCorpus("old192_struct_auto", chunks_struct_lbl, old_vecs, ctx_vecs=old_ctx_vecs)
        e7b = eval_experiment(ic_struct_lbl, ExpSpec("E7b_struct_lbl", "Auto-label with Structure-Aware Suggester (hard)"), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
        e7c = eval_experiment(ic_struct_lbl, ExpSpec("E7c_struct_soft", "Auto-label Structure-Aware + Soft Routing", routing="soft", soft_prior=0.08), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
        pr(e7b, b0)
        pr(e7c, b0)
        tc09_chunk = next(s for c, s in zip(old_chunks, suggestions) if c["chunk_id"] == "CHK-BYT_1851-P21-03")
        print("TC09 CHK-BYT_1851-P21-03 suggested label:", tc09_chunk, flush=True)
        all_results["E7b_struct_lbl"] = e7b
        all_results["E7c_struct_soft"] = e7c
        all_results["E7_tc09_audit"] = tc09_chunk

        # Preliminary combined on old192 (reusing raw rerank cache -> 0 extra rerank pairs!)
        print("\n=== E8_prelim: COMBINED ON OLD192 (RAW RERANK, k=15,10,5) ===", flush=True)
        for k_budget in (15, 10, 5):
            for d2q in (False, True):
                tag_d = "_d2q" if d2q else ""
                sp = ExpSpec(
                    f"E8p_192{tag_d}_k{k_budget}",
                    f"Combined old192 (CC+Soft+CtxBM25{'+D2Q' if d2q else ''}+Interp0.20) k={k_budget}",
                    candidate_k=15, rerank_k=k_budget, routing="soft", soft_prior=0.08,
                    fusion="cc", cc_alpha=0.65, ctx_bm25=True, ctx_dense=False, ctx_rerank=False,
                    doc2query_bm25=d2q, ce_interp=0.20,
                )
                rp = eval_experiment(ic_old, sp, golden, dev_ids, qvecs, old_text_by_id, rr_cache)
                pr(rp, b0)
                all_results[sp.exp_id] = rp

    if stage in ("quality", "pdf_and_ctxrr"):
        # ---------------- E1: PDF Extraction & Structure-Aware Chunking ----------------
        print("\n=== E1: PDF EXTRACTION & STRUCTURE-AWARE CHUNKING ===", flush=True)
        byt_pdf = next((ROOT / "Data/raw").glob("*.pdf"))
        gina_pdf = ROOT / "Data/GINA-2023-Ban-Dich-Tieng-Viet-Hen-Phe-Quan.pdf"
        byt_crit = {38, 39, 41, 42, 43, 44, 45, 46}
        gina_crit, gina_warn = {40, 41, 42, 43}, {19, 20, 49}

        # E1a: quality_pdf hiện có trên repo
        native_chunks = []
        for tag, name, ppath, crit, warn in [
            ("byt_1851", "Bộ Y tế - Quyết định 1851/QĐ-BYT", byt_pdf, byt_crit, set()),
            ("gina_2023", "GINA 2023 (Bản dịch Tiếng Việt)", gina_pdf, gina_crit, gina_warn),
        ]:
            pgs, _ = extract_pages(ppath, ocr="off")
            for idx_c, c in enumerate(chunk_pages(pgs, max_chars=1400), 1):
                lab = label_page(c["pdf_page"], crit, warn)
                native_chunks.append({
                    "chunk_id": f"NAT-{tag.upper()}-{idx_c:04d}",
                    "content": c["content"],
                    "section_title": c["section_title"],
                    "knowledge_store": lab["knowledge_store"],
                    "safety_tier": lab["safety_tier"],
                    "document_name": name,
                    "document_tag": tag,
                    "pdf_page": c["pdf_page"],
                    "pdf_pages": c["pdf_pages"],
                    "has_table": c["has_table"],
                    "citation": f"{name}, PDF Trang {c['pdf_page']}",
                })
        nat_vecs = vec_cache.encode([c["content"] for c in native_chunks], batch_size=8)
        ic_nat = IndexedCorpus(f"native_{len(native_chunks)}", native_chunks, nat_vecs)
        e1a = eval_experiment(ic_nat, ExpSpec("E1a_native_cur", "Current quality_pdf native + baseline15"), golden, dev_ids, qvecs, old_text_by_id, rr_cache, exact_id_possible=False)
        pr(e1a, b0)
        all_results["E1a_native_cur"] = e1a

        # E1b: Structured PDF v2 (StructTree fix + Cell-Clipped Table + Font Headings + Token-Bounded)
        spdf_chunks, spdf_stats = [], []
        for tag, name, ppath, crit, warn in [
            ("byt_1851", "Bộ Y tế - Quyết định 1851/QĐ-BYT", byt_pdf, byt_crit, set()),
            ("gina_2023", "GINA 2023 (Bản dịch Tiếng Việt)", gina_pdf, gina_crit, gina_warn),
        ]:
            chs, st = extract_structured_pdf_chunks(ppath, tag, name, crit, warn, tok)
            spdf_chunks.extend(chs)
            spdf_stats.append(st)
        print("Structured PDF v2 stats:", json.dumps(spdf_stats, ensure_ascii=False), flush=True)
        p15_texts = " ".join(c["content"] for c in spdf_chunks if c["document_tag"] == "byt_1851" and c["pdf_page"] == 15)
        assert "Giới hạn bất kỳ hoạt động nào do hen?" in p15_texts, "Missing BYT page 15 checklist item 4!"
        print("Verified BYT P15 4th checklist item preserved: True", flush=True)

        (OUT_DIR / "structured_pdf_v2_chunks.json").write_text(json.dumps(spdf_chunks, ensure_ascii=False, indent=2), encoding="utf-8")
        spdf_vecs = vec_cache.encode([c["content"] for c in spdf_chunks], batch_size=8)
        spdf_ctx_vecs = vec_cache.encode([contextual_text(c) for c in spdf_chunks], batch_size=8)
        ic_spdf = IndexedCorpus(f"spdf_{len(spdf_chunks)}", spdf_chunks, spdf_vecs, ctx_vecs=spdf_ctx_vecs)
        e1b = eval_experiment(ic_spdf, ExpSpec("E1b_spdf_base15", "Structured PDF v2 + baseline15"), golden, dev_ids, qvecs, old_text_by_id, rr_cache, exact_id_possible=False)
        pr(e1b, b0)
        all_results["E1b_spdf_base15"] = e1b
        all_results["E1b_pdf_stats"] = spdf_stats

        print("\n=== E2b/E8_pdf: CONTEXTUAL RERANK & COMBINED ON STRUCTURED PDF V2 ===", flush=True)
        e2b = eval_experiment(ic_old, ExpSpec("E2b_ctx_bm25_rr", "Contextual BM25 + Contextual Rerank (keep 192 vectors)", ctx_bm25=True, ctx_dense=False, ctx_rerank=True), golden, dev_ids, qvecs, old_text_by_id, rr_cache)
        pr(e2b, b0)
        all_results["E2b_ctx_bm25_rr"] = e2b

        for k_budget in (15, 10, 5):
            spec_pdf = ExpSpec(
                f"E8b_spdf_k{k_budget}", f"Combined on Structured PDF v2 (raw rerank) rerank_k={k_budget}",
                candidate_k=15, rerank_k=k_budget, routing="soft", soft_prior=0.08,
                fusion="cc", cc_alpha=0.65, ctx_bm25=True, ctx_dense=True, ctx_rerank=False,
                ce_interp=0.20,
            )
            rpdf = eval_experiment(ic_spdf, spec_pdf, golden, dev_ids, qvecs, old_text_by_id, rr_cache, exact_id_possible=False)
            pr(rpdf, b0)
            all_results[spec_pdf.exp_id] = rpdf

    sacred_after = verify_sacred_files()
    print("\nSacred SHA-256 verified AFTER:", sacred_after, flush=True)

    # Lưu kết quả tổng hợp & từng câu
    summary_table = {}
    for k, v in all_results.items():
        if isinstance(v, dict) and "all50" in v:
            summary_table[k] = {
                "title": v["title"],
                "corpus": v["corpus"],
                "rerank_k": v["spec"]["rerank_k"],
                "development": v["development"],
                "validation": v["validation"],
                "all50": v["all50"],
                "exact_id_all50": v.get("exact_id_all50"),
                "diff_vs_B0": diff_vs_baseline(b0, v),
            }
    (OUT_DIR / "experiments_summary.json").write_text(json.dumps(summary_table, indent=2, ensure_ascii=False), encoding="utf-8")
    (OUT_DIR / "experiments_full_per_query.json").write_text(json.dumps(all_results, indent=2, ensure_ascii=False), encoding="utf-8")
    print("Saved all results to:", OUT_DIR, flush=True)


if __name__ == "__main__":
    main()
