"""Sinh câu hỏi Doc2Query cho corpus upload 1200 ký tự bằng đúng module backend (prompt v1)."""
import json, os, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
os.environ.setdefault("ALLOWED_LLM_MODELS", "google/gemini-2.5-flash-lite")
from run_stage1 import make_corpus
from src.modules.knowledge.ingest import doc2query as d2q
chunks = make_corpus(json.loads((HERE / "page_records.json").read_text(encoding="utf-8")), size=1200)
t = time.time()
qs = d2q.questions_for(chunks, workers=6)
out = {"model": d2q.model(), "prompt_version": d2q.PROMPT_VERSION, "seconds": round(time.time() - t, 1),
       "items": [{"chunk_id": c["chunk_id"], "questions": q} for c, q in zip(chunks, qs)]}
(HERE / "upload_d2q_questions.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
print("chunks", len(chunks), "with questions", sum(bool(q) for q in qs), "total q", sum(map(len, qs)), "s", out["seconds"])
