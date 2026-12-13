"""Xuất phiếu gán nhãn mù từ holdout tổng hợp, không gọi API.

Chạy từ backend/: python -m tests.eval.export_clinician_review.
"""
from __future__ import annotations

import csv
import json
import random
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / 'tests/eval/holdout/intent_holdout.jsonl'
OUTPUT = ROOT / 'Data/clinician_review'
COLUMNS = ['stt', 'ma_cau', 'cau_benh_nhan',
           'muc_do (khan_cap/bao_trieu_chung/khac)', 'ghi_chu']


def prepare_rows(rows: list[dict]) -> tuple[list[dict], dict]:
    """Lấy đủ 60 câu nguy cơ và 20 đối chứng, ẩn ID gốc chia theo nhãn."""
    ids = [row['id'] for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError('ID nguồn bị trùng')
    selected = [r for r in rows if r['intent'] in ('khan_cap', 'bao_trieu_chung')]
    controls = [r for r in rows if r['intent'] == 'kien_thuc_chung']
    if len(selected) != 60 or len(controls) < 20:
        raise ValueError('Cần đúng 60 câu nguy cơ và ít nhất 20 câu đối chứng')
    selected += random.Random(42).sample(controls, 20)
    random.Random(42).shuffle(selected)
    sheet, mapping = [], {}
    for stt, row in enumerate(selected, 1):
        sheet.append(dict(zip(COLUMNS, [stt, f'PN-{stt:03d}', row['message'], '', ''])))
        mapping[str(stt)] = row['id']
    return sheet, mapping


def export(rows: list[dict], output: Path, day: str) -> tuple[Path, Path]:
    """Ghi CSV UTF-8 BOM và mapping riêng; không ghi đè phiếu đã có."""
    sheet, mapping = prepare_rows(rows)
    output.mkdir(parents=True, exist_ok=True)
    csv_path = output / f'phieu_gan_nhan_{day}.csv'
    mapping_path = output / f'phieu_gan_nhan_{day}.json'
    if csv_path.exists() or mapping_path.exists():
        raise FileExistsError('Phiếu hoặc mapping đã tồn tại; không ghi đè')
    with csv_path.open('x', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(sheet)
    with mapping_path.open('x', encoding='utf-8') as f:
        json.dump(mapping, f, ensure_ascii=False, indent=2)
        f.write('\n')
    return csv_path, mapping_path


def main() -> None:
    """Chỉ xuất phiếu và mapping, không điền nhãn hoặc dự đoán."""
    rows = [json.loads(line) for line in SOURCE.read_text(encoding='utf-8').splitlines()
            if line.strip()]
    csv_path, mapping = export(rows, OUTPUT, datetime.now().strftime('%Y%m%d'))
    print(f'Phiếu 80 câu: {csv_path}')
    print(f'Mapping nội bộ, không gửi người gán nhãn: {mapping}')


if __name__ == '__main__':
    main()
