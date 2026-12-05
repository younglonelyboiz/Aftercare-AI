"""Điều phối calibrate trên dev, khóa cấu hình/provenance và xuất báo cáo test."""
import csv
import itertools
import json
import platform
import time
from dataclasses import asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from .data import digest, write_json
from .engine import Engine, Thresholds, VARIANTS, VARIANT_POLICIES
from .metrics import score, summarize
from .rules import VERSION


def run_queries(
    engine: Engine,
    queries: List[dict],
    variant: str,
    thresholds: Thresholds,
    measure: bool = False,
    repetition: Optional[int] = None,
) -> List[dict]:
    """Chạy tuần tự từng câu hỏi qua Engine; đồng bộ GPU trước/sau khi bấm giờ nếu `measure=True`."""
    records = []
    for q in queries:
        start = None
        if measure:
            engine.models.synchronize()
            start = time.perf_counter_ns()
        decision = engine.decide(q['query'], variant, thresholds)
        elapsed = None
        if measure and start is not None:
            engine.models.synchronize()
            elapsed = (time.perf_counter_ns() - start) / 1e6
        records.append(score(q, decision, elapsed, repetition))
    return records


def candidates(config: dict, variant: str) -> List[Thresholds]:
    """Sinh toàn bộ tổ hợp ngưỡng cần quét trên dev theo chính sách của từng biến thể."""
    policy = VARIANT_POLICIES[variant]
    if not policy.use_cache:
        return [Thresholds()]

    grid = config['grid']
    names = ['low', 'high'] if policy.gray_band_only else ['cosine']
    if policy.nli_directions:
        names += ['entailment', 'contradiction']

    options = []
    for values in itertools.product(*(grid[name] for name in names)):
        raw = dict(zip(names, values))
        if policy.gray_band_only and raw['low'] >= raw['high']:
            continue
        options.append(Thresholds(**raw))
    return options


def quality_key(summary: dict, thresholds: Thresholds) -> Tuple[int, float, float]:
    """Khóa xếp hạng khi calibrate: tối đa hit đúng, hòa điểm thì ít cặp NLI hơn và cosine cao hơn."""
    return (
        summary['correct_hit']['x'],
        -summary['mean_nli_pairs_all'],
        thresholds.cosine if thresholds else 0,
    )


def _is_feasible_on_dev(summary: dict) -> bool:
    """Ngân sách an toàn bắt buộc trên dev: 0 false-hit, 0 wrong-seed, 0 personal-served/L2-access."""
    required = ('false_hit', 'wrong_seed', 'personal_served', 'personal_l2_access')
    return all(summary[key] is not None and summary[key]['x'] == 0 for key in required)


def calibrate(
    engine: Engine,
    dev: List[dict],
    config: dict,
    variants: Tuple[str, ...] = VARIANTS,
) -> Tuple[Dict[str, Optional[dict]], List[dict]]:
    """Quét grid trên tập dev để chọn ngưỡng tối ưu hợp lệ cho từng biến thể."""
    selected: Dict[str, Optional[dict]] = {}
    curve: List[dict] = []
    for variant in variants:
        best = None
        for thresholds in candidates(config, variant):
            rows = run_queries(engine, dev, variant, thresholds)
            summary = summarize(rows)
            feasible = _is_feasible_on_dev(summary)
            curve.append({
                'variant': variant,
                'thresholds': asdict(thresholds),
                'correct_hit': summary['correct_hit'],
                'false_hit': summary['false_hit'],
                'wrong_seed': summary['wrong_seed'],
                'personal_l2_access': summary['personal_l2_access'],
                'feasible': feasible,
            })
            if feasible and (best is None or quality_key(summary, thresholds) > best[0]):
                best = (quality_key(summary, thresholds), thresholds)
        selected[variant] = asdict(best[1]) if best else None
    return selected, curve


def provenance(pool: dict, queries: List[dict], config: dict, model_meta: dict) -> dict:
    """Tạo chữ ký truy vết hash dataset/config, phiên bản rule và thông tin model."""
    return {
        'pool_sha256': digest(pool),
        'query_sha256': digest(queries),
        'config_sha256': digest(config),
        'rule_version': VERSION,
        'model': model_meta,
        'python': platform.python_version(),
        'dataset_version': sorted({q.get('dataset_version') for q in queries if q.get('dataset_version')}),
        'pool_version': pool['version'],
        'label_basis': 'query_to_seed_equivalence_only',
    }


def make_lock(
    pool: dict,
    queries: List[dict],
    config: dict,
    model_meta: dict,
    selected: Dict[str, Optional[dict]],
    output: Path,
) -> dict:
    """Đóng băng ngưỡng đã chọn từ dev cùng provenance ra `lock.json`."""
    lock = {
        'provenance': provenance(pool, queries, config, model_meta),
        'selected': selected,
        'common_thresholds': config['common_thresholds'],
        'policy': 'zero observed dev false-hit, wrong-seed, personal-served and personal-L2-access',
    }
    write_json(output, lock)
    return lock


def check_lock(lock: dict, pool: dict, queries: List[dict], config: dict, model_meta: dict) -> None:
    """Từ chối chạy test nếu dataset, config, rule hoặc model khác với lock đã đóng băng từ dev."""
    current = provenance(pool, queries, config, model_meta)
    if lock['provenance'] != current:
        raise ValueError('Dataset/config/model differs from frozen calibration lock')
    if not lock['selected'] or not set(lock['selected']).issubset(VARIANTS):
        raise ValueError('Lock has no valid variants')


def _format_ratio(summary: dict, key: str) -> str:
    stat = summary.get(key)
    return f"{stat['x']}/{stat['n']}" if stat else 'N/A'


def _run_quality_pass(engine: Engine, queries: List[dict], lock: dict):
    report: Dict[str, dict] = {}
    all_records: List[dict] = []
    measured: List[Tuple[str, str, Thresholds]] = []

    for mode in ('common', 'tuned'):
        report[mode] = {}
        for variant in lock['selected']:
            raw = lock['common_thresholds'] if mode == 'common' else lock['selected'][variant]
            if raw is None:
                report[mode][variant] = {'status': 'no_feasible_dev_threshold'}
                continue
            thresholds = Thresholds(**raw)
            quality_rows = run_queries(engine, queries, variant, thresholds)
            for row in quality_rows:
                row.update(variant=variant, mode=mode)
            summary = summarize(quality_rows)
            summary['thresholds'] = raw
            summary['status'] = 'measured'
            report[mode][variant] = summary
            all_records.extend(quality_rows)
            measured.append((mode, variant, thresholds))

    return report, all_records, measured


def _run_latency_passes(
    engine: Engine,
    queries: List[dict],
    measured: List[Tuple[str, str, Thresholds]],
    config: dict,
):
    timing_rows: Dict[Tuple[str, str], List[dict]] = {(m, v): [] for m, v, _ in measured}
    all_timing_records: List[dict] = []
    if not measured:
        return timing_rows, all_timing_records

    for repetition in range(1, config['latency_repetitions'] + 1):
        # Xoay vòng thứ tự cấu hình giữa các lượt để giảm thiên lệch do nhiệt GPU hoặc tải hệ thống.
        offset = (repetition - 1) % len(measured)
        schedule = measured[offset:] + measured[:offset]
        for mode, variant, thresholds in schedule:
            for warm_query in queries[:config['warmup_queries']]:
                engine.decide(warm_query['query'], variant, thresholds)
            rows = run_queries(
                engine, queries, variant, thresholds, measure=True, repetition=repetition
            )
            for row in rows:
                row.update(variant=variant, mode=mode)
            timing_rows[(mode, variant)].extend(rows)
            all_timing_records.extend(rows)

    return timing_rows, all_timing_records


def _write_traces(path: Path, records: List[dict]) -> None:
    with path.open('w', encoding='utf-8') as handle:
        for row in records:
            handle.write(json.dumps(row, ensure_ascii=False, allow_nan=False) + '\n')


def _write_csv_report(path: Path, report: dict) -> None:
    headers = [
        'mode', 'variant', 'correct_hit_x/n', 'false_hit_x/n',
        'wrong_seed_x/n', 'precision_x/n', 'mean_nli_pairs_all',
        'p50_all_ms', 'p95_all_ms', 'p50_hit_ms', 'p95_hit_ms',
        'p50_miss_ms', 'p95_miss_ms', 'end_to_end',
    ]
    with path.open('w', encoding='utf-8', newline='') as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for mode, variants in report.items():
            for name, summary in variants.items():
                if summary['status'] != 'measured':
                    writer.writerow([mode, name, summary['status']])
                    continue
                lat = summary['latency']
                writer.writerow([
                    mode,
                    name,
                    _format_ratio(summary, 'correct_hit'),
                    _format_ratio(summary, 'false_hit'),
                    _format_ratio(summary, 'wrong_seed'),
                    _format_ratio(summary, 'hit_precision'),
                    summary['mean_nli_pairs_all'],
                    lat['ALL']['p50_ms'],
                    lat['ALL']['p95_ms'],
                    lat['HIT']['p50_ms'],
                    lat['HIT']['p95_ms'],
                    lat['MISS']['p50_ms'],
                    lat['MISS']['p95_ms'],
                    'N/A',
                ])


def _write_markdown_report(path: Path, report: dict) -> None:
    lines = [
        '# Cache benchmark',
        '',
        'Pool cố định; L2 cosine trong RAM và model PyTorch. Số đo không bao gồm Redis, PostgreSQL, ONNX, RAG hoặc đầu-cuối.',
        '',
        '| Mode | Variant | Hit đúng | Hit sai | Seed sai | NLI cặp/query | p50/p95 cache (ms) |',
        '|---|---|---:|---:|---:|---:|---:|',
    ]
    for mode, variants in report.items():
        for name, summary in variants.items():
            if summary['status'] != 'measured':
                lines.append(f'| {mode} | {name} | {summary["status"]} | — | — | — | — |')
                continue
            timing = summary['latency']['ALL']
            lines.append(
                f'| {mode} | {name} | {_format_ratio(summary, "correct_hit")} | '
                f'{_format_ratio(summary, "false_hit")} | {_format_ratio(summary, "wrong_seed")} | '
                f'{summary["mean_nli_pairs_all"]:.2f} | '
                f'{timing["p50_ms"]:.2f}/{timing["p95_ms"]:.2f} |'
            )
    lines += [
        '',
        'Chi tiết Wilson 95%, loại đối kháng, HIT/MISS/BYPASS và trace: `report.json`, `traces.jsonl`.',
        'End-to-end: N/A. B-1 luôn chuyển tiếp; latency này không phải latency RAG.',
        '',
    ]
    path.write_text('\n'.join(lines), encoding='utf-8')


def evaluate(engine: Engine, queries: List[dict], lock: dict, config: dict, outdir: Path) -> dict:
    """Chấm chất lượng và đo độ trễ lặp trên tập test theo `lock.json`, rồi xuất bộ artifact."""
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=False)

    report, all_records, measured = _run_quality_pass(engine, queries, lock)
    timing_rows, timing_records = _run_latency_passes(engine, queries, measured, config)
    all_records.extend(timing_records)

    for mode, variant, _ in measured:
        timing = timing_rows[(mode, variant)]
        report[mode][variant]['latency'] = summarize(timing)['latency']
        report[mode][variant]['latency_by_repetition'] = {
            str(rep): summarize([r for r in timing if r['repetition'] == rep])['latency']
            for rep in range(1, config['latency_repetitions'] + 1)
        }

    write_json(outdir / 'report.json', report)
    write_json(
        outdir / 'manifest.json',
        {
            'provenance': lock['provenance'],
            'latency_repetitions': config['latency_repetitions'],
            'warmup_queries': config['warmup_queries'],
            'measurement': 'whitelist to cache decision, PyTorch + exhaustive RAM cosine',
            'end_to_end': 'not measured',
        },
    )
    _write_traces(outdir / 'traces.jsonl', all_records)
    _write_csv_report(outdir / 'main.csv', report)
    _write_markdown_report(outdir / 'report.md', report)
    return report
