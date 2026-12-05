"""Đọc/kiểm định dữ liệu benchmark JSONL và chuyển đổi dữ liệu v1 (không đọc nội dung đáp án)."""
import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

GROUPS = {
    'EXACT': 'L1_EXACT',
    'PARAPHRASE_EQUIVALENT': 'L2_HIT',
    'PARAPHRASE': 'L2_HIT',
    'NEAR_MISS_ADVERSARIAL': 'MISS_TO_RAG',
    'NEAR_MISS': 'MISS_TO_RAG',
    'NOVEL_WHITELIST_MISS': 'MISS_TO_RAG',
    'NOVEL': 'MISS_TO_RAG',
    'PERSONAL_OR_SYMPTOM_TRAP': 'BYPASS',
    'PERSONAL_TRAP': 'BYPASS',
}


def digest(value: Any) -> str:
    """Tính SHA-256 ổn định của cấu trúc JSON để khóa provenance giữa calibrate và run."""
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(encoded).hexdigest()


def write_json(path: Path, value: Any) -> None:
    Path(path).write_text(
        json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + '\n',
        encoding='utf-8',
    )


def read_json(path: Path) -> Any:
    return json.loads(Path(path).read_text(encoding='utf-8'))


def read_jsonl(path: Path) -> List[dict]:
    return [
        json.loads(line)
        for line in Path(path).read_text(encoding='utf-8').splitlines()
        if line.strip()
    ]


def _normalized_key(text: str) -> str:
    from .rules import normalize
    return re.sub(r'[^a-z0-9]+', '', normalize(text))


def audit_dataset(pool: dict, queries: List[dict]) -> List[dict]:
    """Phát hiện xung đột nhãn tất định (ví dụ query trùng hệt seed nhưng bị gán MISS)."""
    seed_by_query: Dict[str, List[str]] = {}
    for seed in pool['seeds']:
        seed_by_query.setdefault(_normalized_key(seed['query']), []).append(seed['seed_id'])

    issues = []
    for q in queries:
        matching = seed_by_query.get(_normalized_key(q['query']), [])
        if not matching:
            continue
        if q['expected_action'] == 'MISS_TO_RAG':
            issues.append({
                'severity': 'critical',
                'id': q['id'],
                'kind': 'negative_matches_seed_query',
                'matching_seed_ids': matching,
            })
        elif q['expected_action'] in ('L2_HIT', 'L1_EXACT') and not (set(matching) & set(q['acceptable_seed_ids'])):
            issues.append({
                'severity': 'critical',
                'id': q['id'],
                'kind': 'positive_excludes_identical_seed',
                'matching_seed_ids': matching,
            })
    return issues


def _load_seed_pool(seed_path: str) -> Tuple[dict, Set[str]]:
    """Nạp tập seed từ `.jsonl` hoặc `.json` và kiểm tra tính duy nhất, không rỗng."""
    if str(seed_path).endswith('.jsonl'):
        native = read_jsonl(seed_path)
        versions = {s.get('pool_version') for s in native}
        if len(versions) != 1:
            raise ValueError('Seed pool versions differ')
        pool = {
            'version': versions.pop(),
            'reviewed': False,
            'seeds': [
                {
                    'seed_id': s['seed_id'],
                    'query': s['canonical_query'],
                    'intent': s.get('intent'),
                    'family_id': s.get('family_id'),
                    'split': s.get('split'),
                }
                for s in native
            ],
        }
    else:
        pool = read_json(seed_path)
        pool['seeds'] = [
            {
                'seed_id': s['seed_id'],
                'query': s['query'],
                'intent': s.get('intent'),
                'family_id': s.get('family_id'),
                'split': s.get('split'),
            }
            for s in pool['seeds']
        ]

    seeds = pool['seeds']
    if not pool.get('version') or not seeds:
        raise ValueError('Pool version, seeds and queries must be nonempty')
    seed_ids = [s['seed_id'] for s in seeds]
    if len(set(seed_ids)) != len(seed_ids):
        raise ValueError('Duplicate seed IDs')
    for seed in seeds:
        if not seed.get('query', '').strip():
            raise ValueError('Each seed needs a cached query')
    return pool, set(seed_ids)


def _validate_query_schema(q: dict, seen_ids: Set[str], seed_ids: Set[str], allow_unreviewed: bool) -> None:
    if not isinstance(q.get('id'), str) or not q['id'] or q['id'] in seen_ids:
        raise ValueError('Missing/duplicate query ID')
    seen_ids.add(q['id'])

    if q.get('split') not in ('dev', 'test') or q.get('group') not in GROUPS:
        raise ValueError(f"Invalid split/group: {q['id']}")
    if q.get('expected_action') != GROUPS[q['group']]:
        raise ValueError(f"Action/group mismatch: {q['id']}")

    acceptable = q.get('acceptable_seed_ids')
    if not isinstance(acceptable, list) or not set(acceptable) <= seed_ids:
        raise ValueError(f"Unknown/missing acceptable seeds: {q['id']}")
    if bool(acceptable) != (q['expected_action'] in ('L2_HIT', 'L1_EXACT')):
        raise ValueError(f"Action/acceptable seeds mismatch: {q['id']}")

    if not q.get('query', '').strip() or not q.get('family_id'):
        raise ValueError('Query and family_id required')
    if not isinstance(q.get('tags'), list):
        raise ValueError('tags must be a list')
    if q['group'] in ('NEAR_MISS_ADVERSARIAL', 'NEAR_MISS') and not q.get('adversarial_type'):
        raise ValueError('Near-miss needs adversarial_type')

    reviewed = q.get('reviewed') is True or (
        q.get('label_agree') is True and len(q.get('label_by', [])) >= 2
    )
    if not allow_unreviewed and (not reviewed or not (q.get('annotation') or q.get('label_reason'))):
        raise ValueError('Unreviewed labels; review them or use --allow-unreviewed (exploratory)')


def _track_split_leakage(
    q: dict,
    seeds: List[dict],
    seed_ids: Set[str],
    families: Dict[str, str],
    texts: Dict[str, str],
    source_splits: Dict[str, str],
) -> None:
    """Bảo đảm không rò rỉ cùng family, cùng câu hỏi chuẩn hóa hoặc cùng seed gốc giữa dev và test."""
    from .rules import normalize

    for index, key in ((families, q['family_id']), (texts, normalize(q['query']))):
        if key in index and index[key] != q['split']:
            raise ValueError(f"Cross-split family/query leakage: {q['id']}")
        index[key] = q['split']

    sources = q.get('source_seed_ids', q['acceptable_seed_ids'])
    if not sources and q.get('family_id'):
        sources = [s['seed_id'] for s in seeds if s.get('family_id') == q['family_id']]
    if not isinstance(sources, list) or not set(sources) <= seed_ids:
        raise ValueError('Invalid source_seed_ids')
    for sid in sources:
        if sid in source_splits and source_splits[sid] != q['split']:
            raise ValueError(f'Cross-split source seed: {sid}')
        source_splits[sid] = q['split']


def _validate_split_coverage(queries: List[dict]) -> None:
    for split in ('dev', 'test'):
        subset = [q for q in queries if q['split'] == split]
        has_all_actions = (
            any(q['expected_action'] == 'L2_HIT' for q in subset)
            and any(q['expected_action'] == 'MISS_TO_RAG' for q in subset)
            and any(q['expected_action'] == 'BYPASS' for q in subset)
        )
        if not subset or not has_all_actions:
            raise ValueError(f'{split} needs paraphrase, negative and personal trap queries')


def load_dataset(seed_path: str, query_path: str, allow_unreviewed: bool = False) -> Tuple[dict, List[dict]]:
    """Nạp và kiểm tra toàn vẹn schema, trạng thái duyệt nhãn và rò rỉ dev/test."""
    pool, seed_ids = _load_seed_pool(seed_path)
    queries = read_jsonl(query_path)
    if not queries:
        raise ValueError('Pool version, seeds and queries must be nonempty')

    seen_ids: Set[str] = set()
    families: Dict[str, str] = {}
    texts: Dict[str, str] = {}
    source_splits: Dict[str, str] = {}
    for q in queries:
        _validate_query_schema(q, seen_ids, seed_ids, allow_unreviewed)
        _track_split_leakage(q, pool['seeds'], seed_ids, families, texts, source_splits)

    _validate_split_coverage(queries)
    return pool, queries


def prepare_legacy(source: str, destination: str) -> dict:
    """Chuyển đổi bộ dữ liệu v1 sang định dạng JSONL thăm dò (giữ nguyên nhãn cũ để rà lại)."""
    raw = read_json(source)
    dest = Path(destination)
    dest.mkdir(parents=True, exist_ok=False)

    seeds = [
        {'seed_id': s['seed_id'], 'query': s['canonical_query'], 'intent': s.get('intent')}
        for s in raw['cache_seed_pool']
    ]
    write_json(
        dest / 'seeds.json',
        {'version': 'legacy-converted-v1', 'reviewed': False, 'source_sha256': digest(raw), 'seeds': seeds},
    )

    queries = []
    for q in raw['eval_queries']:
        sid = q.get('expected_seed_id') or q.get('near_seed_id')
        family = sid or q['id']
        # Chia dev/test đề xuất theo hash family (cần duyệt tay lại trước khi dùng chính thức).
        split = 'test' if int(hashlib.sha256(family.encode()).hexdigest(), 16) % 5 < 2 else 'dev'
        queries.append({
            'id': q['id'],
            'query': q['query'],
            'group': q['split'],
            'split': split,
            'family_id': family,
            'source_seed_ids': [sid] if sid else [],
            'acceptable_seed_ids': [q['expected_seed_id']] if q.get('expected_seed_id') else [],
            'expected_action': q['expected_action'],
            'tags': [],
            'adversarial_type': q.get('adversarial_type'),
            'reviewed': False,
            'label_by': [],
            'annotation': q.get('failure_risk_reason', ''),
        })

    (dest / 'queries.jsonl').write_text(
        ''.join(json.dumps(q, ensure_ascii=False) + '\n' for q in queries),
        encoding='utf-8',
    )
    return {
        'seeds': len(seeds),
        'queries': len(queries),
        'warning': 'Exploratory conversion; review query-equivalence labels, families and split before formal use.',
    }
