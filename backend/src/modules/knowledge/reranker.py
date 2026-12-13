"""Cross-Encoder BAAI/bge-reranker-v2-m3 + RRF. Mô hình nạp lười ở lần rerank đầu."""
from __future__ import annotations
from src.core.config import env_value

import os
from typing import Any, Dict, List, Tuple


class RerankEngine:
    def __init__(self, model_name: str | None = None, device: str | None = None):
        self._model_name = model_name or env_value("RERANKER_MODEL", "BAAI/bge-reranker-v2-m3")
        self._device_pref = device or env_value("RERANKER_DEVICE", "cuda")
        self._reranker = None

    @property
    def reranker(self):
        if self._reranker is None:
            import torch
            from sentence_transformers import CrossEncoder
            device = "cuda" if (self._device_pref == "cuda" and torch.cuda.is_available()) else "cpu"
            # fp16 trên GPU: v2-m3 (~568M tham số) nạp fp32 cùng bge-m3 gây OOM trên GPU 4 GB.
            kwargs = {"torch_dtype": torch.float16} if device == "cuda" else {}
            self._reranker = CrossEncoder(self._model_name, device=device, model_kwargs=kwargs)
        return self._reranker

    @staticmethod
    def reciprocal_rank_fusion(dense_candidates: List[Dict[str, Any]],
                               bm25_candidates: List[Dict[str, Any]],
                               k: int = 60, top_n: int = 15) -> List[str]:
        rrf_scores: Dict[str, float] = {}
        for rank, item in enumerate(dense_candidates, start=1):
            cid = item["chunk_id"]
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (k + rank))
        for rank, item in enumerate(bm25_candidates, start=1):
            cid = item["chunk_id"]
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + (1.0 / (k + rank))
        sorted_by_rrf = sorted(rrf_scores.items(), key=lambda x: x[1], reverse=True)
        return [cid for cid, _ in sorted_by_rrf[:top_n]]

    @staticmethod
    def convex_combination_fusion(dense_scores: Dict[str, float],
                                  bm25_scores: Dict[str, float],
                                  alpha: float = 0.75, top_n: int = 15) -> List[str]:
        """Hợp nhất bằng tổ hợp lồi trên điểm chuẩn hóa min-max (Bruch et al., TOIS 2023).

        score = alpha * norm(dense) + (1 - alpha) * norm(bm25), chuẩn hóa trên hợp các ứng viên.
        Hai dict nên chứa điểm của mọi ứng viên trong hợp; id thiếu điểm ở một nhánh coi như
        điểm thấp nhất của nhánh đó. Đánh giá offline: α=0.75 tốt nhất trên dev
        (docs/BAO_CAO_THUC_NGHIEM_E1_E8_20261211.md).
        """
        ids = sorted(set(dense_scores) | set(bm25_scores))
        if not ids:
            return []

        def norm(scores: Dict[str, float]) -> Dict[str, float]:
            vals = [scores[i] for i in ids if i in scores]
            if not vals:
                return {i: 0.0 for i in ids}
            lo, hi = min(vals), max(vals)
            span = hi - lo
            return {i: ((scores[i] - lo) / span if span > 0 else 1.0) if i in scores else 0.0
                    for i in ids}

        dn, bn = norm(dense_scores), norm(bm25_scores)
        fused = {i: alpha * dn[i] + (1.0 - alpha) * bn[i] for i in ids}
        return sorted(ids, key=lambda i: (-fused[i], i))[:top_n]

    def rerank(self, query: str, candidate_ids: List[str],
               chunk_by_id: Dict[str, Dict[str, Any]], top_k: int = 3) -> List[Tuple[str, float]]:
        if not candidate_ids:
            return []
        pairs = [[query, chunk_by_id[cid]["content"]] for cid in candidate_ids]
        scores = self.reranker.predict(pairs, batch_size=4)
        if hasattr(scores, "tolist"):
            scores_list = scores.tolist()
            if isinstance(scores_list, (int, float)):
                scores_list = [float(scores_list)]
        else:
            scores_list = [float(s) for s in scores]
        reranked = sorted(zip(candidate_ids, scores_list), key=lambda x: x[1], reverse=True)
        return [(cid, float(score)) for cid, score in reranked[:top_k]]
