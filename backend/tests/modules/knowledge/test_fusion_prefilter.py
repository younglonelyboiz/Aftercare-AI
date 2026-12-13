"""Fusion CC (IR_FUSION=cc) và lọc chunk đã duyệt trước khi lấy ứng viên."""
import pytest

from src.modules.knowledge.bm25 import BM25SearchEngine, tokenize_vietnamese
from src.modules.knowledge.reranker import RerankEngine
from src.modules.knowledge.retriever import PgVectorRetriever

K1, K2 = "KHO_1_CANH_BAO_CO_DO_CAP_CUU", "KHO_2_CHAM_SOC_HOI_PHUC_THEO_DOI"

CHUNKS = [
    {"chunk_id": "a", "content": "súc miệng sau khi xịt thuốc corticoid", "knowledge_store": K2},
    {"chunk_id": "b", "content": "khó thở nhiều gọi cấp cứu ngay", "knowledge_store": K1},
    {"chunk_id": "c", "content": "súc miệng tránh nấm họng khi dùng bình xịt", "knowledge_store": K2},
    {"chunk_id": "d", "content": "lịch tái khám định kỳ", "knowledge_store": K2},
]


def _bm25():
    eng = BM25SearchEngine()
    chunks = [dict(c, tokens=tokenize_vietnamese(c["content"])) for c in CHUNKS]
    eng.build_index(chunks)
    return eng


# --- Convex Combination ---

def test_cc_alpha_one_is_dense_order():
    out = RerankEngine.convex_combination_fusion({"x": 0.9, "y": 0.5, "z": 0.1},
                                                 {"x": 0.0, "y": 9.0, "z": 5.0}, alpha=1.0)
    assert out == ["x", "y", "z"]


def test_cc_alpha_zero_is_bm25_order():
    out = RerankEngine.convex_combination_fusion({"x": 0.9, "y": 0.5, "z": 0.1},
                                                 {"x": 0.0, "y": 9.0, "z": 5.0}, alpha=0.0)
    assert out == ["y", "z", "x"]


def test_cc_uses_score_magnitude_unlike_rrf():
    # y gần bằng x ở dense nhưng vượt xa ở BM25 -> CC đưa y lên đầu.
    dense = {"x": 0.80, "y": 0.79, "z": 0.10}
    bm25 = {"x": 0.0, "y": 10.0, "z": 9.0}
    assert RerankEngine.convex_combination_fusion(dense, bm25, alpha=0.75)[0] == "y"


def test_cc_missing_score_treated_as_min_and_top_n():
    out = RerankEngine.convex_combination_fusion({"x": 1.0, "y": 0.0}, {"z": 3.0}, alpha=0.5, top_n=2)
    assert len(out) == 2 and "x" in out


def test_cc_empty():
    assert RerankEngine.convex_combination_fusion({}, {}) == []


# --- BM25 lọc trước ---

def test_bm25_allowed_ids_filters_before_top_k():
    eng = _bm25()
    # Kho 4 đoạn: từ có mặt ở 2/4 đoạn có IDF = 0, nên dùng từ hiếm (mỗi từ chỉ ở 1 đoạn).
    q = tokenize_vietnamese("corticoid corticoid nấm")
    assert eng.search(q, "ALL", candidate_k=1)[0]["chunk_id"] == "a"
    res = eng.search(q, "ALL", candidate_k=1, allowed_ids={"c"})
    assert [r["chunk_id"] for r in res] == ["c"]  # a bị loại trước khi cắt top-1


def test_bm25_allowed_empty_returns_nothing():
    eng = _bm25()
    assert eng.search(tokenize_vietnamese("súc miệng"), "ALL", allowed_ids=set()) == []


def test_bm25_all_scores_covers_pool():
    eng = _bm25()
    s = eng.all_scores(tokenize_vietnamese("súc miệng"), K2)
    assert set(s) == {"a", "c", "d"} and s["d"] == 0.0


# --- Retriever với store giả ---

class FakeStore:
    class embedder:  # noqa: N801
        @staticmethod
        def embed_text(q):
            return [0.0]

    def __init__(self, scores):
        self.scores = scores
        self.calls = []

    def search_dense(self, query, store_filter=None, candidate_k=15, allowed_ids=None, query_vector=None):
        self.calls.append(allowed_ids)
        pool = [c for c in CHUNKS if store_filter in (None, "ALL") or c["knowledge_store"] == store_filter]
        if allowed_ids is not None:
            pool = [c for c in pool if c["chunk_id"] in allowed_ids]
        ranked = sorted(pool, key=lambda c: -self.scores[c["chunk_id"]])[:candidate_k]
        return [{"chunk_id": c["chunk_id"], "similarity_score": self.scores[c["chunk_id"]]} for c in ranked]

    def dense_scores(self, qv, ids):
        return {i: self.scores[i] for i in ids}


class FakeRouter:
    def route_query_store(self, q):
        return "ALL"


def _retriever(scores):
    r = PgVectorRetriever.__new__(PgVectorRetriever)
    r.router = FakeRouter()
    r.vector_store = FakeStore(scores)
    r.bm25_engine = _bm25()
    r.reranker_engine = RerankEngine.__new__(RerankEngine)  # không tải model
    r.chunk_by_id = {c["chunk_id"]: dict(c, section_title="", citation="", safety_tier="",
                                         document_tag="", document_name="", pdf_page=1) for c in CHUNKS}
    return r


SCORES = {"a": 0.9, "b": 0.8, "c": 0.3, "d": 0.2}


@pytest.mark.parametrize("fusion", ["rrf", "cc"])
def test_retriever_never_returns_unapproved(monkeypatch, fusion):
    monkeypatch.setenv("IR_FUSION", fusion)
    r = _retriever(SCORES)
    out = r.retrieve("súc miệng", top_k=5, use_reranker=False, allowed_ids={"c", "d"})
    assert out and {o["chunk_id"] for o in out} <= {"c", "d"}
    assert r.vector_store.calls == [{"c", "d"}]


def test_retriever_cc_differs_from_rrf_when_bm25_strong(monkeypatch):
    scores = {"a": 0.50, "b": 0.51, "c": 0.49, "d": 0.10}
    monkeypatch.setenv("IR_FUSION", "cc")
    top_cc = _retriever(scores).retrieve("súc miệng nấm họng bình xịt", top_k=1, use_reranker=False)
    assert top_cc[0]["chunk_id"] == "c"  # BM25 rất mạnh bù cho dense hơi thấp
    monkeypatch.setenv("IR_FUSION", "rrf")
    top_rrf = _retriever(scores).retrieve("súc miệng nấm họng bình xịt", top_k=4, use_reranker=False)
    assert {o["chunk_id"] for o in top_rrf} >= {"a", "c"}


# --- service.search ---

def test_service_search_prefilters_and_short_circuits(monkeypatch):
    from src.modules.knowledge import service as ks

    seen = {}

    class R:
        def retrieve(self, q, top_k=3, allowed_ids=None):
            seen["allowed"] = allowed_ids
            return [{"chunk_id": "c1", "content": "x"}]

    ks.set_retriever(R())
    try:
        monkeypatch.setattr(ks, "approved_chunk_ids", lambda session=None: set())
        assert ks.search("q", ctx=None) == [] and "allowed" not in seen
        monkeypatch.setattr(ks, "approved_chunk_ids", lambda session=None: {"c1"})
        assert [e.ref_id for e in ks.search("q", ctx=None)] == ["c1"]
        assert seen["allowed"] == {"c1"}
    finally:
        ks.set_retriever(None)


def test_retriever_dedups_identical_content_and_fills_top_k(monkeypatch):
    monkeypatch.setenv("IR_FUSION", "rrf")
    r = _retriever(SCORES)
    r.chunk_by_id["c"] = dict(r.chunk_by_id["c"], content=r.chunk_by_id["a"]["content"])  # c trùng nội dung a
    out = r.retrieve("súc miệng", top_k=3, use_reranker=False)
    contents = [o["content"] for o in out]
    assert len(out) == 3 and len(set(contents)) == 3
    assert [o["rank"] for o in out] == [1, 2, 3]
    assert all(o["pdf_pages"] == [1] for o in out)
