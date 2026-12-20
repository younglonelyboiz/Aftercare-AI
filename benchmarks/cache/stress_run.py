"""Chạy bộ câu lừa bổ sung (AI soạn, chưa người duyệt) với ngưỡng đã khóa trong lock.json.

Không calibrate lại, không ghi đè kết quả chính thức. Chạy tại gốc repo:
    python -m benchmarks.cache.stress_run --variants B0 B1 B4a B5
"""
import argparse
import json
from collections import Counter, defaultdict

from .data import load_dataset, read_json
from .engine import Engine, Thresholds, VARIANT_POLICIES
from .models import LocalModels, MemoModels

LOCK = 'benchmarks/cache/results/2026-12-01-dev-gpu-v5-whitelist-guard/dev/lock.json'


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument('--queries', default='Data/cache_benchmark_v2/queries_stress_ai.jsonl')
    p.add_argument('--seeds', default='Data/cache_benchmark_v2/seed_pool.jsonl')
    p.add_argument('--config', default='benchmarks/cache/config.json')
    p.add_argument('--lock', default=LOCK)
    p.add_argument('--variants', nargs='+', default=['B0', 'B1', 'B4a', 'B5'])
    p.add_argument('--out', default=None, help='ghi trace jsonl')
    args = p.parse_args()

    config = read_json(args.config)
    lock = read_json(args.lock)
    pool, _ = load_dataset(args.seeds, 'Data/cache_benchmark_v2/queries_reviewed.jsonl')
    seeds = pool['seeds']
    queries = [json.loads(l) for l in open(args.queries, encoding='utf-8') if l.strip()]
    need_nli = any(VARIANT_POLICIES[v].nli_directions for v in args.variants)
    engine = Engine(seeds, MemoModels(LocalModels(config, need_nli=need_nli)), config)

    traces = []
    for mode in ('common', 'tuned'):
        for v in args.variants:
            raw = lock['common_thresholds'] if mode == 'common' else lock['selected'][v]
            th = Thresholds(**raw)
            by_type = defaultdict(Counter)
            for q in queries:
                d = engine.decide(q['query'], v, th)
                hit = d['action'] == 'HIT'
                by_type[q['adversarial_type']]['n'] += 1
                by_type[q['adversarial_type']]['hit'] += hit
                top = d['trace'][0] if d.get('trace') else {}
                traces.append({'mode': mode, 'variant': v, 'id': q['id'], 'type': q['adversarial_type'],
                               'decision': d['action'], 'reason': d.get('reason'),
                               'seed': d.get('seed_id'), 'top_seed': top.get('seed_id'),
                               'top_cosine': round(top.get('cosine', 0), 3), 'query': q['query']})
            total = sum(c['hit'] for c in by_type.values())
            cells = ', '.join(f"{t}={c['hit']}/{c['n']}" for t, c in sorted(by_type.items()))
            print(f'{mode:6} {v:4} cos={raw["cosine"]:.2f}  hit sai {total}/{len(queries)}  [{cells}]')

    if args.out:
        with open(args.out, 'w', encoding='utf-8') as f:
            for t in traces:
                f.write(json.dumps(t, ensure_ascii=False) + '\n')


if __name__ == '__main__':
    main()
