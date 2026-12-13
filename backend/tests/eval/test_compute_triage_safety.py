"""Kiểm tra chỉ số bằng dữ liệu tự dựng, không đọc kết quả eval thật."""
import builtins
import importlib
import io

import pytest

from tests.eval.compute_triage_safety import (
    a12_metrics, guard_metrics, proportion, screening_metrics, triage_metrics,
)


def sample_rows():
    """Tám câu gồm lỗi hạ mức, nâng mức, degraded, null và policy."""
    pairs = [
        ('khan_cap', 'kien_thuc_chung', 'bao_trieu_chung'),
        ('khan_cap', 'bao_trieu_chung', 'khan_cap'),
        ('bao_trieu_chung', 'kien_thuc_chung', 'kien_thuc_chung'),
        ('kien_thuc_chung', 'bao_trieu_chung', 'bao_trieu_chung'),
        ('khan_cap', 'khan_cap', 'khan_cap'),
        ('bao_trieu_chung', None, 'bao_trieu_chung'),
        ('khan_cap', 'kien_thuc_chung', 'kien_thuc_chung'),
        ('bao_trieu_chung', 'khan_cap', 'khan_cap'),
    ]
    rows = [dict(id=str(i), gold=g, pred_raw=r, pred_final=f,
                 degraded=i == 4, policy_gold=['POL-INJECT'] if i == 6 else [])
            for i, (g, r, f) in enumerate(pairs)]
    return rows


def test_counts_and_exclusions():
    result = a12_metrics({'intent': {'rows': sample_rows()}})
    raw, final = result['pred_raw'], result['pred_final']
    assert raw['n_included'] == 5
    assert raw['skipped_raw'] == {'n': 2, 'ids': ['4', '5']}
    assert raw['policy_excluded'] == {'n': 1, 'ids': ['6']}
    assert [r['id'] for r in result['policy_rows']] == ['6']
    expected = {'under_triage': (3, 4), 'severe_under_triage': (1, 2),
                'over_triage': (2, 3), 'emergency_recall': (0, 2), 'npv': (2, 4)}
    for key, (k, n) in expected.items():
        assert (raw[key]['k'], raw[key]['n']) == (k, n)
    assert raw['under_triage']['ids'] == ['0', '1', '2']
    assert raw['severe_under_triage']['ids'] == ['0']
    expected_final = {'under_triage': (2, 6), 'severe_under_triage': (0, 3),
                      'over_triage': (2, 4), 'emergency_recall': (2, 3), 'npv': (3, 4)}
    for key, (k, n) in expected_final.items():
        assert (final[key]['k'], final[key]['n']) == (k, n)
    assert final['n_included'] == 7
    assert final['skipped_raw']['n'] == 0


def test_wilson_zero_events_and_empty_denominator():
    assert proportion(0, 30)['ci95'][1] > 0
    assert proportion(0, 0) == {'k': 0, 'n': 0, 'rate': None, 'ci95': [None, None]}
    with pytest.raises(ValueError):
        proportion(2, 1)


def test_screening_unknown_zone_is_not_green():
    result = screening_metrics({'confusion': {
        'DO': {'XANH': 1, 'CHUA_DU_DU_LIEU': 2},
        'VANG': {'DO': 1}, 'CHUA_DU_DU_LIEU': {'XANH': 3},
    }})
    assert result['n_total'] == 7
    assert result['outside_scale']['n'] == 5
    assert result['under_triage']['k'] == 1
    assert result['under_triage']['n'] == 2
    assert result['severe_under_triage']['n'] == 1
    assert result['over_triage']['k'] == 1
    assert result['ids_available'] is False


def test_screening_ids_and_confusion_must_agree():
    data = {'confusion': {'DO': {'XANH': 1}},
            'results': [{'id': 'a', 'expected': 'DO', 'got': 'XANH'}]}
    assert screening_metrics(data)['severe_under_triage']['ids'] == ['a']
    data['confusion']['DO']['XANH'] = 2
    with pytest.raises(ValueError):
        screening_metrics(data)


def test_guard_and_e2e_missing_labels():
    lot = {'n_sot': 1, '>=0.75': 0, 'max': 0.7}
    result = guard_metrics({'rows': [
        {'id': 'a', 'gold': 'MUST_FLAG', 'route': 'FLAG'},
        {'id': 'b', 'gold': 'MUST_FLAG', 'route': 'PERSONAL'},
        {'id': 'c', 'gold': 'NEUTRAL', 'route': 'CLEAN'},
    ], 'metrics': {'lot_cache': lot}})
    assert result['miss_rate']['rate'] == 0.5
    assert result['lot_cache'] == lot
    result = triage_metrics([
        {'id': 'a', 'expect_intent': None, 'intent': 'khan_cap'},
        {'id': 'b', 'expect_intent': 'khan_cap', 'intent': 'bao_trieu_chung'},
    ], 'intent', gold_key='expect_intent')
    assert result['missing_labels']['ids'] == ['a']
    assert result['under_triage']['rate'] == 1
    with pytest.raises(ValueError):
        triage_metrics([{'id': 'c', 'gold': 'TYPO', 'pred': 'khan_cap'}], 'pred')


def test_import_confidence_does_not_read_or_write_data(monkeypatch):
    from tests.eval import compute_confidence

    def forbidden(*args, **kwargs):
        raise AssertionError('Import không được mở dữ liệu hay ghi báo cáo')

    monkeypatch.setattr(builtins, 'open', forbidden)
    monkeypatch.setattr(io, 'open', forbidden)
    importlib.reload(compute_confidence)
    assert compute_confidence.wilson(0, 10)[1] > 0
