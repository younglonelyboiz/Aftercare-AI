"""Các adapter chạy model PyTorch cục bộ và lớp bọc memoize phục vụ calibration.

Module này tuân theo mẫu Adapter + Decorator:
- `ModelBackend` định nghĩa giao diện chuẩn giữa mô hình thật (`LocalModels`) và mô hình giả trong unit test.
- `LocalModels` đóng gói `SentenceTransformer` (embedding) và `AutoModelForSequenceClassification` (NLI).
- `MemoModels` là Decorator lưu cache kết quả suy luận trong RAM cho bước quét ngưỡng `calibrate`
  (tuyệt đối không dùng khi đo latency thực tế).
"""
import math
from typing import Dict, List, Optional, Protocol, Tuple


class ModelBackend(Protocol):
    """Giao diện chuẩn cho backend embedding và NLI của harness benchmark."""

    def token_count(self, query: str) -> int: ...
    def embed(self, texts: List[str]) -> List[List[float]]: ...
    def nli(self, pairs: List[Tuple[str, str]]) -> Tuple[List[Dict[str, float]], int]: ...
    def synchronize(self) -> None: ...


def unit(vector: List[float]) -> List[float]:
    """Chuẩn hóa vector về độ dài L2 = 1 để tích vô hướng tương đương cosine similarity."""
    values = [float(x) for x in vector]
    norm = math.sqrt(sum(x * x for x in values))
    if not values or not math.isfinite(norm) or norm == 0:
        raise ValueError('Invalid embedding')
    return [x / norm for x in values]


def cosine(a: List[float], b: List[float]) -> float:
    """Tính cosine similarity giữa hai vector đã được chuẩn hóa đơn vị."""
    if len(a) != len(b):
        raise ValueError('Embedding dimension mismatch')
    return sum(x * y for x, y in zip(a, b))


class LocalModels:
    """Adapter chạy model BGE-M3 và NLI mDeBERTa cục bộ bằng PyTorch (không gọi API ngoài)."""

    def __init__(self, config: dict, need_nli: bool = True):
        import random
        import numpy as np
        import torch

        self.torch = torch
        self.device = config['device']
        self.max_length = config['max_length']
        self.batch_size = config['batch_size']

        # Khóa seed trước khi nạp model để bảo đảm tính tái lập giữa các lượt chạy.
        random.seed(config['seed'])
        np.random.seed(config['seed'])
        torch.manual_seed(config['seed'])

        if self.device.startswith('cuda') and not torch.cuda.is_available():
            raise ValueError('CUDA requested but unavailable')

        self.embedding = self._load_embedding_model(config)
        self.nli_model, self.tokenizer, self.labels = (
            self._load_nli_model(config) if need_nli else (None, None, {})
        )
        self.metadata = self._build_metadata(need_nli)

    def _load_embedding_model(self, config: dict):
        from sentence_transformers import SentenceTransformer

        return SentenceTransformer(
            config['embedding_model'],
            device=self.device,
            revision=config.get('embedding_revision'),
            local_files_only=config['local_files_only'],
        )

    def _load_nli_model(self, config: dict):
        from transformers import AutoModelForSequenceClassification, AutoTokenizer

        opts = {
            'revision': config.get('nli_revision'),
            'local_files_only': config['local_files_only'],
        }
        tokenizer = AutoTokenizer.from_pretrained(config['nli_model'], **opts)
        model = (
            AutoModelForSequenceClassification.from_pretrained(config['nli_model'], **opts)
            .to(self.device)
            .eval()
        )
        labels = self._resolve_nli_labels(model, config.get('nli_label_map'))
        return model, tokenizer, labels

    @staticmethod
    def _resolve_nli_labels(model, explicit_map: Optional[Dict[str, int]]) -> Dict[str, int]:
        """Ánh xạ chỉ số logit sang 3 nhãn entailment/contradiction/neutral; lỗi nếu không rõ ràng."""
        if explicit_map:
            labels = dict(explicit_map)
        else:
            labels = {}
            for idx, raw_label in model.config.id2label.items():
                name = raw_label.lower()
                if name in ('entailment', 'contradiction', 'neutral'):
                    labels[name] = int(idx)
        if set(labels) != {'entailment', 'contradiction', 'neutral'} or set(labels.values()) != {0, 1, 2}:
            raise ValueError('Ambiguous NLI label mapping; set nli_label_map explicitly')
        return labels

    def _build_metadata(self, need_nli: bool) -> dict:
        import sentence_transformers
        import transformers

        first_module = self.embedding[0] if len(self.embedding) else None
        embedding_config = getattr(getattr(first_module, 'auto_model', None), 'config', None)
        return {
            'backend': 'pytorch-ram-exhaustive',
            'device': self.device,
            'torch': self.torch.__version__,
            'transformers': transformers.__version__,
            'sentence_transformers': sentence_transformers.__version__,
            'gpu': self.torch.cuda.get_device_name() if self.device.startswith('cuda') else None,
            'nli_resolved_revision': getattr(self.nli_model.config, '_commit_hash', None) if need_nli else None,
            'embedding_resolved_revision': getattr(embedding_config, '_commit_hash', None),
            'nli_label_map': self.labels,
            'dtype': 'float32',
            'batch_size': self.batch_size,
            'concurrency': 1,
        }

    def token_count(self, query: str) -> int:
        """Đếm số token thật theo tokenizer của model embedding (không thêm special tokens)."""
        return len(self.embedding.tokenizer.encode(query, add_special_tokens=False, truncation=False))

    def embed(self, texts: List[str]) -> List[List[float]]:
        """Mã hóa danh sách văn bản thành vector đơn vị."""
        vectors = self.embedding.encode(
            texts,
            batch_size=self.batch_size,
            show_progress_bar=False,
            normalize_embeddings=True,
        )
        return [unit(v) for v in vectors]

    def nli(self, pairs: List[Tuple[str, str]]) -> Tuple[List[Dict[str, float]], int]:
        """Chấm xác suất NLI cho danh sách cặp (premise, hypothesis) theo batch."""
        if self.nli_model is None:
            raise ValueError('NLI adapter not loaded')
        results, calls = [], 0
        for start in range(0, len(pairs), self.batch_size):
            chunk = pairs[start:start + self.batch_size]
            # Không cắt ngắn âm thầm (silent truncation) vì có thể làm mất phần phủ định/điều kiện ở cuối câu.
            encoded = self.tokenizer(
                [premise for premise, _ in chunk],
                [hyp for _, hyp in chunk],
                padding=True,
                truncation=False,
                return_tensors='pt',
            )
            if encoded['input_ids'].shape[1] > self.max_length:
                raise ValueError('NLI input exceeds max_length; review data/config, not silent truncation')
            encoded = {k: v.to(self.device) for k, v in encoded.items()}
            with self.torch.inference_mode():
                probs = self.nli_model(**encoded).logits.softmax(-1).cpu().tolist()
            for prob in probs:
                results.append({name: prob[idx] for name, idx in self.labels.items()})
            calls += 1
        return results, calls

    def synchronize(self) -> None:
        """Đồng bộ CUDA trước khi bấm giờ để tránh đo sai do thực thi bất đồng bộ trên GPU."""
        if self.device.startswith('cuda'):
            self.torch.cuda.synchronize()


class MemoModels:
    """Decorator lưu cache embedding/NLI trong RAM; CHỈ dùng cho bước calibrate, không dùng đo latency."""

    def __init__(self, base: ModelBackend):
        self.base = base
        self.vectors: Dict[str, List[float]] = {}
        self.scores: Dict[Tuple[str, str], Dict[str, float]] = {}

    def token_count(self, query: str) -> int:
        return self.base.token_count(query)

    def embed(self, texts: List[str]) -> List[List[float]]:
        missing = list(dict.fromkeys(t for t in texts if t not in self.vectors))
        if missing:
            self.vectors.update(zip(missing, self.base.embed(missing)))
        return [self.vectors[t] for t in texts]

    def nli(self, pairs: List[Tuple[str, str]]) -> Tuple[List[Dict[str, float]], int]:
        missing = list(dict.fromkeys(p for p in pairs if p not in self.scores))
        if missing:
            scores, _ = self.base.nli(missing)
            self.scores.update(zip(missing, scores))
        return [self.scores[p] for p in pairs], 0

    def synchronize(self) -> None:
        self.base.synchronize()
