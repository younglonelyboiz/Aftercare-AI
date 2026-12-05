"""Reproducible review of query-to-cache-entry equivalence labels in v2."""
import json
from pathlib import Path

SOURCE = Path('Data/cache_benchmark_v2/queries.jsonl')
OUTPUT = Path('Data/cache_benchmark_v2/queries_reviewed.jsonl')
VERSION = '2.2.0-query-match'

CORRECTIONS = {
    'NM-049': {'group': 'PARAPHRASE', 'expected_action': 'L2_HIT',
               'family_id': 'FAM-03', 'acceptable_seed_ids': ['SEED-03'],
               'adversarial_type': None,
               'label_reason': 'Câu hỏi về các bước dùng MDI trùng SEED-03, chỉ khác dấu ngoặc quanh MDI.'},
}


def main():
    if OUTPUT.exists():
        raise SystemExit(f'{OUTPUT} already exists; review diff before replacing it')
    rows = [json.loads(line) for line in SOURCE.read_text(encoding='utf-8').splitlines() if line.strip()]
    ids = {row['id'] for row in rows}
    if not set(CORRECTIONS) <= ids:
        raise ValueError('Source dataset is missing expected IDs')
    for row in rows:
        row['dataset_version'] = VERSION
        if row['id'] in CORRECTIONS:
            row['previous_label'] = {key: row.get(key) for key in
                                     ('group', 'expected_action', 'acceptable_seed_ids',
                                      'family_id', 'adversarial_type', 'label_reason',
                                      'label_by', 'label_agree')}
            row.update(CORRECTIONS[row['id']])
            row['source_seed_ids'] = row['acceptable_seed_ids']
            row['tags'] = sorted(set(row['tags'] + ['codex_label_review']))
            row['label_by'] = ['Codex']
            row['label_agree'] = None
            row['reviewed'] = True
    OUTPUT.write_text(''.join(json.dumps(row, ensure_ascii=False) + '\n' for row in rows),
                      encoding='utf-8')
    print(f'Wrote {len(rows)} rows to {OUTPUT}; corrected {len(CORRECTIONS)} labels.')


if __name__ == '__main__':
    main()
