"""Đánh giá các cách kiểm tra grounding trên pairs.jsonl.

Chạy từ thư mục backend:  python ../Data/grounding_eval/eval_grounding.py
Chỉ số: supported bị chặn oan (false reject) và unsupported lọt qua (false accept).
"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from src.modules.assistant.guards.claim_grounding import (  # noqa: E402
    is_extractively_grounded, is_lexically_grounded)

def main():
    chunks = {c["chunk_id"]: c["content"] for c in json.load(open(ROOT / "Data/rag_chunks_with_page_index.json"))}
    pairs = [json.loads(l) for l in open(Path(__file__).with_name("pairs.jsonl"))]
    checks = {"nguyen_van (hien tai)": is_extractively_grounded, "do_trung_tu (muc 1)": is_lexically_grounded}
    report = {}
    for name, fn in checks.items():
        fr = fa = 0; wrong = []
        for p in pairs:
            ok = fn(p["answer"], [{"citation": p["chunk_id"], "content": chunks[p["chunk_id"]]}])
            if p["supported"] and not ok: fr += 1; wrong.append(p["id"])
            if not p["supported"] and ok: fa += 1; wrong.append(p["id"])
        n_s = sum(p["supported"] for p in pairs); n_u = len(pairs) - n_s
        report[name] = {"chan_oan": f"{fr}/{n_s}", "lot_cau_sai": f"{fa}/{n_u}",
                        "do_chinh_xac": round(1 - (fr + fa) / len(pairs), 3), "sai": wrong}
    print(json.dumps(report, ensure_ascii=False, indent=1))
    Path(__file__).with_name("ket_qua.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
