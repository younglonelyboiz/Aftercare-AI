"""Nạp câu hỏi Doc2Query có sẵn (Data/hype_questions.json) vào metadata của corpus 192.

Chỉ thêm metadata.d2q_questions / d2q_model / d2q_prompt_version; không đổi content, embedding hay mã băm
liên kết, nên tài liệu không cần duyệt lại. Chỉ nạp cho chunk có sha256(content) khớp chunk_hash lúc sinh
câu hỏi (nội dung đã sửa thì bỏ qua). Chạy lại nhiều lần cho cùng kết quả.

Chạy thử (chỉ đọc):  python -m scripts.load_d2q_questions
Ghi thật:            python -m scripts.load_d2q_questions --apply
Sau đó bật IR_D2Q=1 và khởi động lại backend để BM25 dùng câu hỏi.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

from sqlalchemy import select

from src.core.db import get_session_factory
from src.modules.knowledge.models import MedicalKnowledgeChunk

SOURCE = Path(__file__).resolve().parents[2] / "Data" / "hype_questions.json"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true", help="ghi vào database (mặc định chỉ chạy thử)")
    args = ap.parse_args()

    src = json.loads(SOURCE.read_text(encoding="utf-8"))
    items = {it["chunk_id"]: it for it in src["items"]}
    stats = {"in_file": len(items), "found": 0, "updated": 0, "unchanged": 0, "hash_mismatch": [],
             "missing_in_db": 0, "questions": 0}
    with get_session_factory()() as s:
        rows = {c.chunk_id: c for c in s.scalars(
            select(MedicalKnowledgeChunk).where(MedicalKnowledgeChunk.chunk_id.in_(list(items))))}
        stats["missing_in_db"] = len(items) - len(rows)
        for cid, it in items.items():
            c = rows.get(cid)
            if c is None:
                continue
            stats["found"] += 1
            if hashlib.sha256(c.content.encode("utf-8")).hexdigest() != it["chunk_hash"]:
                stats["hash_mismatch"].append(cid)
                continue
            qs = it.get("questions") or []
            new = {"d2q_questions": qs, "d2q_model": it.get("model", src.get("model")),
                   "d2q_prompt_version": it.get("prompt_version", src.get("prompt_version"))}
            meta = c.meta or {}
            if all(meta.get(k) == v for k, v in new.items()):
                stats["unchanged"] += 1
                continue
            c.meta = {**meta, **new}
            stats["updated"] += 1
            stats["questions"] += len(qs)
        if args.apply:
            s.commit()
        else:
            s.rollback()
    stats["mode"] = "APPLY" if args.apply else "DRY-RUN (không ghi)"
    print(json.dumps(stats, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
