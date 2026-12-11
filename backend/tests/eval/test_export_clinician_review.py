"""Kiểm tra phiếu mù bằng dữ liệu giả, không đọc holdout thật."""
import csv
import json

import pytest

from tests.eval.export_clinician_review import COLUMNS, export, prepare_rows


def test_blind_sheet_selection_encoding_and_mapping(tmp_path):
    rows = [dict(id=f'{label}-{i}', intent=label, message=f'Câu giả {label} {i}, có dấu')
            for label in ('khan_cap', 'bao_trieu_chung', 'kien_thuc_chung')
            for i in range(30)]
    sheet, mapping = prepare_rows(rows)
    assert (sheet, mapping) == prepare_rows(rows)
    assert len(sheet) == len(mapping) == 80
    selected = set(mapping.values())
    assert sum(x.startswith('kien_thuc_chung-') for x in selected) == 20
    assert all(r['id'] in selected for r in rows if r['intent'] != 'kien_thuc_chung')
    for row in sheet:
        assert list(row) == COLUMNS
        assert row['ma_cau'].startswith('PN-')
        assert not row[COLUMNS[3]] and not row['ghi_chu']
    csv_path, json_path = export(rows, tmp_path, '20261210')
    assert csv_path.read_bytes().startswith(b'\xef\xbb\xbf')
    with csv_path.open(encoding='utf-8-sig', newline='') as f:
        actual = list(csv.DictReader(f))
    assert len(actual) == 80
    assert [r['cau_benh_nhan'] for r in actual] == [r['cau_benh_nhan'] for r in sheet]
    assert json.loads(json_path.read_text()) == mapping
    with pytest.raises(FileExistsError):
        export(rows, tmp_path, '20261210')


def test_reject_incomplete_cohort():
    with pytest.raises(ValueError):
        prepare_rows([])
