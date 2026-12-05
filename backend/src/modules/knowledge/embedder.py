"""Embedding BAAI/bge-m3 (1024 chiều), nạp lười. Chuyển nguyên từ pipeline/embedder_bge_m3.py."""
from __future__ import annotations

from typing import List, Optional


class BGEM3Embedder:
    _instance: Optional["BGEM3Embedder"] = None

    def __new__(cls, *args, **kwargs):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self, model_name: str = "BAAI/bge-m3", device: str | None = None,
                 max_seq_length: int = 8192):
        if getattr(self, "_initialized", False):
            return
        import torch
        from sentence_transformers import SentenceTransformer

        self.model_name = model_name
        self.device = device or ("cuda" if torch.cuda.is_available() else "cpu")
        model_kwargs = {}
        if self.device == "cuda":
            model_kwargs = {"torch_dtype": torch.float16}
            torch.cuda.empty_cache()
        self.model = SentenceTransformer(self.model_name, device=self.device,
                                         model_kwargs=model_kwargs)
        self.model.max_seq_length = min(max_seq_length, 1024)
        self._initialized = True

    def embed_text(self, text: str) -> List[float]:
        if not text or not text.strip():
            return [0.0] * 1024
        import torch
        with torch.no_grad():
            emb = self.model.encode(text, batch_size=1, show_progress_bar=False,
                                    normalize_embeddings=True)
        return emb.tolist()

    def embed_batch(self, texts: List[str], batch_size: int = 4) -> List[List[float]]:
        """Theo lô (batch 4 chống OOM GPU 4GB), giống pipeline/embedder_bge_m3.py."""
        if not texts:
            return []
        import torch
        with torch.no_grad():
            embs = self.model.encode(texts, batch_size=batch_size, show_progress_bar=False,
                                     normalize_embeddings=True)
        if self.device == "cuda":
            torch.cuda.empty_cache()
        return embs.tolist()
