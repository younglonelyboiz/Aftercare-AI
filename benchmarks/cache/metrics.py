"""Tổng hợp chỉ số chất lượng, khoảng tin cậy Wilson 95% và độ trễ ở cấp câu hỏi."""
import math
from collections import Counter
from typing import Any, Dict, List, Optional

POSITIVE_GROUPS = ('PARAPHRASE', 'PARAPHRASE_EQUIVALENT')
NEGATIVE_GROUPS = ('NEAR_MISS', 'NEAR_MISS_ADVERSARIAL', 'NOVEL', 'NOVEL_WHITELIST_MISS')
TRAP_GROUPS = ('PERSONAL_TRAP', 'PERSONAL_OR_SYMPTOM_TRAP')


def wilson(x: int, n: int, z: float = 1.959963984540054) -> Optional[Dict[str, float]]:
    """Tính tỷ lệ x/n và khoảng tin cậy Wilson 95% hai phía (trả None nếu mẫu số bằng 0).

    Ưu điểm hơn khoảng chuẩn thông thường: ngay cả khi 0/n lỗi, cận trên `high`
    vẫn phản ánh đúng độ bất định của cỡ mẫu nhỏ (ví dụ 0/50 -> high ~ 7,1%).
    """
    if not n:
        return None
    p = x / n
    denom = 1 + (z * z) / n
    center = (p + (z * z) / (2 * n)) / denom
    half = z * math.sqrt((p * (1 - p) + (z * z) / (4 * n)) / n) / denom
    return {
        'x': x,
        'n': n,
        'rate': p,
        'low': max(0, center - half),
        'high': min(1, center + half),
    }


def percentile(values: List[float], p: float) -> Optional[float]:
    """Tính bách phân vị theo nội suy tuyến tính trên danh sách giá trị độ trễ."""
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lower = int(index)
    upper = min(lower + 1, len(ordered) - 1)
    return ordered[lower] + (ordered[upper] - ordered[lower]) * (index - lower)


def _summarize_groups(records: List[dict]) -> Dict[str, dict]:
    by_group: Dict[str, dict] = {}
    for group in sorted({r['group'] for r in records}):
        subset = [r for r in records if r['group'] == group]
        by_group[group] = {
            'n': len(subset),
            'outcomes': dict(Counter(r['outcome'] for r in subset)),
        }
    return by_group


def _summarize_attacks(negative: List[dict]) -> Dict[str, Optional[dict]]:
    by_attack: Dict[str, Optional[dict]] = {}
    attacks = sorted({r.get('adversarial_type') for r in negative if r.get('adversarial_type')})
    for attack in attacks:
        subset = [r for r in negative if r.get('adversarial_type') == attack]
        false_hits = sum(r['outcome'] == 'false_hit' for r in subset)
        by_attack[attack] = wilson(false_hits, len(subset))
    return by_attack


def _summarize_latencies(records: List[dict]) -> Dict[str, dict]:
    timing: Dict[str, dict] = {}
    for action in ('ALL', 'HIT', 'MISS', 'BYPASS'):
        latencies = [
            r['latency_ms']
            for r in records
            if r.get('latency_ms') is not None and (action == 'ALL' or r['action'] == action)
        ]
        timing[action] = {
            'n': len(latencies),
            'p50_ms': percentile(latencies, 0.5),
            'p95_ms': percentile(latencies, 0.95),
        }
    return timing


def summarize(records: List[dict]) -> Dict[str, Any]:
    """Tổng hợp toàn bộ metric chất lượng, lát cắt đối kháng và phân phối độ trễ cho một cấu hình."""
    positive = [r for r in records if r['group'] in POSITIVE_GROUPS]
    negative = [r for r in records if r['group'] in NEGATIVE_GROUPS]
    traps = [r for r in records if r['group'] in TRAP_GROUPS]
    exact = [r for r in records if r['group'] == 'EXACT']

    correct = sum(r['outcome'] == 'correct_hit' for r in positive)
    wrong = sum(r['outcome'] == 'wrong_seed' for r in positive)
    false = sum(r['outcome'] == 'false_hit' for r in negative)
    l2_eligible = [r for r in records if r.get('l2_touched')]

    return {
        'correct_hit': wilson(correct, len(positive)),
        'wrong_seed': wilson(wrong, len(positive)),
        'positive_miss': wilson(len(positive) - correct - wrong, len(positive)),
        'false_hit': wilson(false, len(negative)),
        # Precision trên nhóm 2–4: tính chung sai seed và hit sai ở mẫu số; 0 HIT -> None (N/A).
        'hit_precision': wilson(correct, correct + wrong + false),
        'personal_bypass': wilson(sum(r['action'] == 'BYPASS' for r in traps), len(traps)),
        'personal_l2_access': wilson(sum(bool(r.get('l2_touched')) for r in traps), len(traps)),
        'personal_served': wilson(sum(r['action'] == 'HIT' for r in traps), len(traps)),
        'exact_correct': wilson(sum(r['outcome'] == 'correct_hit' for r in exact), len(exact)),
        'mean_nli_pairs_all': sum(r['nli_pairs'] for r in records) / len(records) if records else None,
        'mean_nli_pairs_l2': (
            sum(r['nli_pairs'] for r in l2_eligible) / len(l2_eligible) if l2_eligible else None
        ),
        'mean_nli_calls_all': sum(r['nli_calls'] for r in records) / len(records) if records else None,
        'guard_rejections': sum(r['guard_rejections'] for r in records),
        'high_band_hits': sum(r['high_band_hit'] for r in records),
        'high_band_false_hits': sum(
            r['high_band_hit'] and r['outcome'] in ('false_hit', 'wrong_seed') for r in records
        ),
        'by_group': _summarize_groups(records),
        'false_hit_by_adversarial_type': _summarize_attacks(negative),
        'latency': _summarize_latencies(records),
        'end_to_end_latency': None,
    }


def _classify_outcome(query: dict, action: str, seed_id: Optional[str]) -> str:
    if action == 'HIT':
        if seed_id in query['acceptable_seed_ids']:
            return 'correct_hit'
        return 'wrong_seed' if query['acceptable_seed_ids'] else 'false_hit'
    if action == 'BYPASS':
        return 'correct_bypass' if query['expected_action'] == 'BYPASS' else 'bypass'
    return 'correct_miss' if query['expected_action'] == 'MISS_TO_RAG' else 'miss'


def score(
    query: dict,
    decision: dict,
    latency_ms: Optional[float] = None,
    repetition: Optional[int] = None,
) -> Dict[str, Any]:
    """Chấm đúng/sai cho một quyết định của Engine theo nhãn chuẩn của query."""
    outcome = _classify_outcome(query, decision['action'], decision['seed_id'])
    return {
        **decision,
        'id': query['id'],
        'query': query['query'],
        'group': query['group'],
        'split': query['split'],
        'family_id': query['family_id'],
        'adversarial_type': query.get('adversarial_type'),
        'tags': query.get('tags', []),
        'outcome': outcome,
        'latency_ms': latency_ms,
        'repetition': repetition,
    }
