"""CLI điều phối benchmark L2 cache: `python -m benchmarks.cache {prepare-v1,validate,calibrate,run}`."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .data import audit_dataset, load_dataset, prepare_legacy, read_json, write_json
from .engine import Engine, VARIANTS, VARIANT_POLICIES
from .models import LocalModels, MemoModels
from .runner import calibrate, check_lock, evaluate, make_lock


def _needs_nli(variants) -> bool:
    return any(bool(VARIANT_POLICIES[v].nli_directions) for v in variants)


def _cmd_prepare_v1(args) -> None:
    print(json.dumps(prepare_legacy(args.source, args.out), ensure_ascii=False, indent=2))


def _cmd_validate(args, pool, queries, _config, issues) -> None:
    payload = {
        'seed_count': len(pool['seeds']),
        'query_count': len(queries),
        'split': dict(Counter(q['split'] for q in queries)),
        'group': dict(Counter(q['group'] for q in queries)),
        'label_basis': 'query_to_seed_equivalence_only',
        'label_conflicts': issues,
    }
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _cmd_calibrate(args, pool, queries, config, _issues) -> None:
    variants = tuple(dict.fromkeys(args.variants))
    models = LocalModels(config, need_nli=_needs_nli(variants))
    engine = Engine(pool['seeds'], MemoModels(models), config)
    dev_queries = [q for q in queries if q['split'] == 'dev' and q['group'] != 'EXACT']
    selected, curve = calibrate(engine, dev_queries, config, variants)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=False)
    make_lock(pool, queries, config, models.metadata, selected, out_dir / 'lock.json')
    write_json(out_dir / 'dev_curve.json', curve)
    print(json.dumps({'selected': selected, 'curve_points': len(curve), 'output': str(out_dir)}, ensure_ascii=False, indent=2))


def _cmd_run(args, pool, queries, config, _issues) -> None:
    lock = read_json(args.lock)
    models = LocalModels(config, need_nli=_needs_nli(lock['selected']))
    check_lock(lock, pool, queries, config, models.metadata)
    engine = Engine(pool['seeds'], models, config)
    test_queries = [q for q in queries if q['split'] == 'test' and q['group'] != 'EXACT']
    report = evaluate(engine, test_queries, lock, config, args.out)
    print(json.dumps({'output': args.out, 'modes': list(report), 'test_queries': len(test_queries)}, ensure_ascii=False, indent=2))


_DATASET_HANDLERS = {
    'validate': _cmd_validate,
    'calibrate': _cmd_calibrate,
    'run': _cmd_run,
}


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='Offline L2 cache ablation benchmark')
    sub = parser.add_subparsers(dest='command', required=True)

    prepare = sub.add_parser('prepare-v1')
    prepare.add_argument('--source', default='Data/cache_benchmark_dataset.json')
    prepare.add_argument('--out', required=True)

    for command in ('validate', 'calibrate', 'run'):
        p = sub.add_parser(command)
        p.add_argument('--seeds', default='Data/cache_benchmark_v2/seed_pool.jsonl')
        p.add_argument('--queries', default='Data/cache_benchmark_v2/queries_reviewed.jsonl')
        p.add_argument('--config', default='benchmarks/cache/config.json')
        p.add_argument('--allow-unreviewed', action='store_true')
        if command in ('calibrate', 'run'):
            p.add_argument(
                '--allow-label-conflicts',
                action='store_true',
                help='Exploratory only: run despite deterministic label conflicts',
            )
        if command == 'calibrate':
            p.add_argument('--out', required=True)
            p.add_argument(
                '--variants',
                nargs='+',
                choices=VARIANTS,
                default=list(VARIANTS),
                help='Run a subset, e.g. B-1 B0 B1, when NLI is unavailable',
            )
        if command == 'run':
            p.add_argument('--lock', required=True)
            p.add_argument('--out', required=True)

    return parser


def main() -> None:
    args = _build_parser().parse_args()
    if args.command == 'prepare-v1':
        _cmd_prepare_v1(args)
        return

    pool, queries = load_dataset(args.seeds, args.queries, args.allow_unreviewed)
    config = read_json(args.config)
    issues = audit_dataset(pool, queries)
    if args.command != 'validate' and issues and not args.allow_label_conflicts:
        raise SystemExit(
            f'Dataset has {len(issues)} deterministic label conflict(s): '
            f'{[x["id"] for x in issues]}. Review labels or use '
            '--allow-label-conflicts for exploratory runs only.'
        )
    _DATASET_HANDLERS[args.command](args, pool, queries, config, issues)


if __name__ == '__main__':
    main()
