"""Động cơ suy luận L2 cho ma trận ablation B-1 và B0–B5.

Áp dụng Strategy Pattern (`VariantPolicy` + `VARIANT_POLICIES`) để mô tả đồng nhất
hành vi của từng cấu hình thay vì rải `if variant == ...` khắp hàm quyết định.
"""
from dataclasses import asdict, dataclass
import math
from typing import Any, Dict, List, Tuple

from .models import ModelBackend, cosine
from .rules import Guard, prefilter


@dataclass(frozen=True)
class VariantPolicy:
    """Chiến lược quyết định cache cho một cấu hình trong ma trận ablation."""

    name: str
    use_cache: bool = True
    use_guard: bool = False
    nli_directions: Tuple[str, ...] = ()
    gray_band_only: bool = False


VARIANT_POLICIES: Dict[str, VariantPolicy] = {
    'B-1': VariantPolicy(name='B-1', use_cache=False),
    'B0': VariantPolicy(name='B0'),
    'B1': VariantPolicy(name='B1', use_guard=True),
    'B2': VariantPolicy(name='B2', nli_directions=('new_to_cache', 'cache_to_new')),
    'B3': VariantPolicy(name='B3', use_guard=True, nli_directions=('new_to_cache', 'cache_to_new')),
    'B4a': VariantPolicy(name='B4a', use_guard=True, nli_directions=('new_to_cache',)),
    'B4b': VariantPolicy(name='B4b', use_guard=True, nli_directions=('cache_to_new',)),
    'B5': VariantPolicy(
        name='B5',
        use_guard=True,
        nli_directions=('new_to_cache', 'cache_to_new'),
        gray_band_only=True,
    ),
}

VARIANTS = tuple(VARIANT_POLICIES)


@dataclass(frozen=True)
class Thresholds:
    """Bộ ngưỡng cắt cho cosine, xác suất NLI và dải vùng xám của B5."""

    cosine: float = 0.85
    entailment: float = 0.9
    contradiction: float = 0.05
    low: float = 0.85
    high: float = 0.93

    def __post_init__(self):
        values = asdict(self)
        if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in values.values()):
            raise ValueError('Thresholds must be finite numbers')
        if not (
            -1 <= self.cosine <= 1
            and -1 <= self.low < self.high <= 1
            and 0 <= self.entailment <= 1
            and 0 <= self.contradiction <= 1
        ):
            raise ValueError('Invalid threshold ranges')


class Engine:
    """Thực thi chuỗi lọc Whitelist -> Top-3 Cosine -> Guard -> NLI cho một câu hỏi."""

    def __init__(self, seeds: List[dict], models: ModelBackend, config: dict):
        self.seeds = seeds
        self.models = models
        self.config = config
        self.guard = Guard(config['guard'])
        self.seed_vectors = models.embed([s['query'] for s in seeds])
        self.positive = models.embed(config['whitelist']['positive_examples'])
        self.negative = models.embed(config['whitelist']['negative_examples'])

    def _empty_decision(self) -> Dict[str, Any]:
        return {
            'action': 'MISS',
            'seed_id': None,
            'l2_touched': False,
            'nli_pairs': 0,
            'nli_calls': 0,
            'embedding_calls': 0,
            'guard_rejections': 0,
            'trace': [],
            'reason': None,
            'high_band_hit': False,
        }

    def _check_whitelist(self, query: str, out: Dict[str, Any]):
        """Chạy pre-filter tất định rồi mới embed câu hỏi và kiểm tra biên độ whitelist."""
        reason = prefilter(query, self.config['whitelist'], self.models.token_count(query))
        if reason:
            out.update(action='BYPASS', reason=reason)
            return None

        vector = self.models.embed([query])[0]
        out['embedding_calls'] = 1
        pos_sim = max(cosine(vector, p) for p in self.positive)
        neg_sim = max(cosine(vector, n) for n in self.negative)
        margin = pos_sim - neg_sim
        out['whitelist_margin'] = margin
        if margin < self.config['whitelist']['margin']:
            out.update(action='BYPASS', reason='whitelist_margin')
            return None
        return vector

    def _top_k_seeds(self, vector: List[float], k: int = 3):
        """Xếp hạng ứng viên theo cosine giảm dần; hòa điểm thì ưu tiên seed_id nhỏ hơn để tất định."""
        return sorted(
            zip(self.seeds, self.seed_vectors),
            key=lambda item: (-cosine(vector, item[1]), item[0]['seed_id']),
        )[:k]

    def _verify_nli(
        self,
        query: str,
        seed_query: str,
        policy: VariantPolicy,
        thresholds: Thresholds,
    ) -> Tuple[bool, Dict[str, Dict[str, float]], int, int]:
        """Chạy mô hình NLI theo các chiều của cấu hình và kiểm tra xác suất hợp lệ."""
        pair_by_dir = {
            'new_to_cache': (query, seed_query),
            'cache_to_new': (seed_query, query),
        }
        pairs = [pair_by_dir[d] for d in policy.nli_directions]
        scores, calls = self.models.nli(pairs)
        if len(scores) != len(pairs):
            raise ValueError('NLI adapter returned wrong number of scores')
        if any(
            not math.isfinite(s[k]) or not 0 <= s[k] <= 1
            for s in scores
            for k in ('entailment', 'contradiction', 'neutral')
        ):
            raise ValueError('Invalid NLI probabilities')

        nli_trace = dict(zip(policy.nli_directions, scores))
        passed = all(
            s['entailment'] >= thresholds.entailment and s['contradiction'] <= thresholds.contradiction
            for s in scores
        )
        return passed, nli_trace, len(pairs), calls

    def decide(self, query: str, variant: str, thresholds: Thresholds) -> Dict[str, Any]:
        """Quyết định `HIT`, `MISS` hoặc `BYPASS` cho một câu hỏi theo biến thể `variant`."""
        policy = VARIANT_POLICIES.get(variant)
        if policy is None:
            raise ValueError(f'Unknown variant {variant}')

        out = self._empty_decision()
        if not policy.use_cache:
            out['reason'] = 'no_cache_reference'
            return out

        vector = self._check_whitelist(query, out)
        if vector is None:
            return out

        out['l2_touched'] = True
        min_cosine = thresholds.low if policy.gray_band_only else thresholds.cosine

        for seed, seed_vector in self._top_k_seeds(vector, k=3):
            score = cosine(vector, seed_vector)
            trace: Dict[str, Any] = {'seed_id': seed['seed_id'], 'cosine': score}
            out['trace'].append(trace)

            if score < min_cosine:
                trace['rejected'] = 'cosine'
                continue

            if policy.use_guard:
                passed_guard, reasons = self.guard.compare(query, seed['query'])
                trace['guard_mismatches'] = reasons
                if not passed_guard:
                    out['guard_rejections'] += 1
                    trace['rejected'] = 'guard'
                    continue

            high_band = policy.gray_band_only and score >= thresholds.high
            if policy.nli_directions and not high_band:
                passed_nli, nli_trace, n_pairs, n_calls = self._verify_nli(
                    query, seed['query'], policy, thresholds
                )
                out['nli_pairs'] += n_pairs
                out['nli_calls'] += n_calls
                trace['nli'] = nli_trace
                if not passed_nli:
                    trace['rejected'] = 'nli'
                    continue

            out.update(action='HIT', seed_id=seed['seed_id'], high_band_hit=high_band)
            trace['accepted'] = True
            break

        return out
