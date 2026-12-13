import os
from typing import Collection, List, Dict, Any, Optional
from src.core.config import env_value
from src.modules.knowledge.query_router import QueryRouter
from src.modules.knowledge.bm25 import BM25SearchEngine, tokenize_vietnamese
from src.modules.knowledge.reranker import RerankEngine
from src.modules.knowledge.pgvector_store import PgVectorStore
from src.modules.knowledge.ingest.doc2query import index_text

class PgVectorRetriever:
    """Retriever Orchestrator điều phối pipeline tìm kiếm 4 tầng:
    
    1. Router: Xác định phân kho câu hỏi (Kho 1 Cấp cứu vs Kho 2 Chăm sóc tại nhà).
    2. Candidate Retrieval: Tìm kiếm song song Dense (PgVector) + Sparse (BM25).
    3. Fusion: RRF (mặc định) hoặc Convex Combination khi IR_FUSION=cc (alpha IR_CC_ALPHA, mặc định 0.75).
    4. Reranking: Chấm điểm lại bằng Cross-Encoder (BAAI/bge-reranker-v2-m3).
    """

    def __init__(self):
        self.router = QueryRouter()
        self.vector_store = PgVectorStore()
        self.bm25_engine = BM25SearchEngine()
        self.reranker_engine = RerankEngine()

        # Cache in-memory metadata và khởi tạo chỉ mục BM25
        self.chunk_by_id: Dict[str, Dict[str, Any]] = {}
        self._load_corpus()

    def _load_corpus(self):
        chunks = self.vector_store.fetch_all_chunks()
        for c in chunks:
            # IR_D2Q=1: thêm câu hỏi Doc2Query (metadata) vào BM25; mặc định chỉ nội dung + tiêu đề như cũ.
            c["tokens"] = tokenize_vietnamese(index_text(c["content"], c["section_title"], c.get("d2q_questions")))
            self.chunk_by_id[c["chunk_id"]] = c
        self.bm25_engine.build_index(chunks)

    def retrieve(
        self,
        query: str,
        top_k: int = 3,
        knowledge_store_filter: Optional[str] = None,
        use_reranker: bool = True,
        allowed_ids: Optional[Collection[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Thực thi pipeline truy vấn thông tin.

        allowed_ids: chỉ lấy ứng viên trong tập này (vd. chunk đã duyệt), áp dụng cho cả
        dense và BM25 trước khi lấy top-k. None = không lọc.
        """
        # 1. Routing
        store = knowledge_store_filter or self.router.route_query_store(query)

        # 2. Candidate Retrieval
        query_vector = self.vector_store.embedder.embed_text(query)
        dense_candidates = self.vector_store.search_dense(
            query, store_filter=store, candidate_k=15,
            allowed_ids=allowed_ids, query_vector=query_vector,
        )
        query_tokens = tokenize_vietnamese(query)
        bm25_candidates = self.bm25_engine.search(
            query_tokens, store_filter=store, candidate_k=15, allowed_ids=allowed_ids
        )

        # 3. Fusion. Số ứng viên đưa vào cross-encoder: mặc định 15 (cấu hình đã đánh giá);
        # production chạy CPU có thể đặt RERANK_CANDIDATES=10 để giảm độ trễ rerank.
        top_n = int(env_value("RERANK_CANDIDATES", "15"))
        if env_value("IR_FUSION", "rrf").lower() == "cc":
            candidate_ids = self._cc_fusion(
                query_vector, query_tokens, store, dense_candidates, bm25_candidates, top_n
            )
        else:
            candidate_ids = self.reranker_engine.reciprocal_rank_fusion(
                dense_candidates=dense_candidates,
                bm25_candidates=bm25_candidates,
                k=60,
                top_n=top_n,
            )

        if not candidate_ids:
            return []

        # 4. Cross-Encoder Reranking
        if use_reranker:
            final_scored = self.reranker_engine.rerank(
                query=query,
                candidate_ids=candidate_ids,
                chunk_by_id=self.chunk_by_id,
                top_k=len(candidate_ids),  # chấm hết pool (≤ rerank budget) để còn đủ top_k sau khử trùng
            )
        else:
            final_scored = [(cid, 1.0) for cid in candidate_ids]

        # 5. Format Output
        results = []
        seen_content = set()
        for cid, score in final_scored:
            c = self.chunk_by_id.get(cid)
            if not c:
                continue
            key = " ".join(c["content"].split())
            if key in seen_content:  # khử trùng: cùng nội dung (vd. chunk lặp giữa hai bản) chỉ trả một lần
                continue
            seen_content.add(key)
            if len(results) >= top_k:
                break
            results.append({
                "rank": len(results) + 1,
                "pdf_pages": c.get("pdf_pages") or ([c["pdf_page"]] if c.get("pdf_page") else []),
                "document_version": c.get("document_version"),
                "chunk_id": c["chunk_id"],
                "content": c["content"],
                "section_title": c["section_title"],
                "citation": c["citation"],
                "safety_tier": c["safety_tier"],
                "knowledge_store": c["knowledge_store"],
                "document_tag": c["document_tag"],
                "document_name": c["document_name"],
                "pdf_page": c["pdf_page"],
                "similarity_score": score,
                "rerank_score": score,
            })

        return results

    def _cc_fusion(self, query_vector, query_tokens, store, dense_candidates, bm25_candidates, top_n):
        """Convex Combination trên hợp ứng viên, dùng điểm đầy đủ của cả hai nhánh cho mỗi ứng viên."""
        union = {c["chunk_id"] for c in dense_candidates} | {c["chunk_id"] for c in bm25_candidates}
        if not union:
            return []
        dense = {c["chunk_id"]: c["similarity_score"] for c in dense_candidates}
        missing = union - set(dense)
        if missing:
            dense.update(self.vector_store.dense_scores(query_vector, missing))
        bm25_all = self.bm25_engine.all_scores(query_tokens, store_filter=store)
        bm25 = {cid: bm25_all.get(cid, 0.0) for cid in union}
        return self.reranker_engine.convex_combination_fusion(
            dense, bm25, alpha=float(env_value("IR_CC_ALPHA", "0.75")), top_n=top_n
        )
