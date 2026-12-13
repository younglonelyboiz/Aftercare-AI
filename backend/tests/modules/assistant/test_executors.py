"""Kiểm thử executor độc lập bằng tool giả và các ranh giới của đặc tả."""
from datetime import date, datetime
from uuid import UUID

import pytest

from src.core.errors import Forbidden
from src.core.security import AuthContext
from src.modules.assistant.executors.follow_up import GetEpisodeInfoTool
from src.modules.assistant.executors.medication import compute_doses_today, compute_medication_action, compute_medication_list
from src.modules.assistant.executors.registry import execute, executor_tools
from src.modules.assistant.schemas import Evidence, ToolResult
from src.modules.assistant.tools.get_active_plan import GetActivePlanArgs, render_plan
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.observation.schemas import MedicationTickIn
from tests.eval.run_executor_eval import evaluate, fake_registry, load_cases, unexpected_numbers

NOW = datetime.fromisoformat('2026-12-10T10:00:00+07:00')
CTX = AuthContext(UUID(int=1), 'benh_nhan', patient_id=UUID(int=2))
EP = UUID(int=10)


@pytest.mark.parametrize('case', load_cases(), ids=lambda c: c['id'] + ':' + c['code'])
def test_handwritten_cases(case):
    assert evaluate([case])['failures'] == []


def test_date_objects_duplicate_slots_and_logs():
    nd = {'thuoc': [{'med_key': 'm', 'cach_dung': 'theo_lich', 'gio': ['08:00', '08:00', '20:00']}]}
    logs = [{'med_key': 'm', 'ngay_du_kien': date(2026, 12, 10), 'gio_du_kien': '08:00', 'dung_thuc_te_luc': NOW}] * 2
    assert compute_doses_today(nd, logs, NOW) == {'ngay': '2026-12-10', 'tong': 2, 'da_dung': 1, 'chua_toi_gio': 1, 'qua_gio_chua_dung': 0}


def test_action_payload_boundary_and_idempotency():
    nd = {'thuoc': [{'med_key': 'm', 'cach_dung': 'theo_lich', 'gio': ['11:00', '11:01']}]}
    result = compute_medication_action(nd, [], NOW, EP)
    assert len(result['items']) == 1
    item = result['items'][0]
    assert item['payload'] == {'med_key': 'm', 'ngay_du_kien': '2026-12-10', 'gio_du_kien': '11:00'}
    assert MedicationTickIn.model_validate(item['payload']).model_dump(mode='json', exclude_unset=True) == item['payload']
    assert item['idempotency_key'] == f'{EP}:m:2026-12-10:11:00'
    assert result == compute_medication_action(nd, [], NOW, EP)


def test_prn_dates_and_source_sentences():
    med = {'med_key': 'p', 'ten': 'Thuốc thử', 'lieu': '2 nhát', 'cach_dung': 'khi_can',
           'dieu_kien': 'Theo kế hoạch', 'tu_ngay': '2026-12-10', 'den_ngay': '2026-12-10'}
    nd = {'thuoc': [med, dict(med, med_key='expired', den_ngay='2026-12-09')]}
    data = compute_medication_list(nd, NOW)
    assert data['khi_can'] == [med] and data['theo_lich'] == []
    assert data['cau_nguon'] == ['Thuốc cắt cơn Thuốc thử được dùng 2 nhát mỗi lần theo kế hoạch.',
                                'Thuốc Thuốc thử dùng từ ngày 10/12/2026 đến hết ngày 10/12/2026.']
    assert all(s in render_plan(nd).splitlines() for s in data['cau_nguon'])


def test_no_plan_followup_and_navigation_do_not_require_plan():
    tools, calls = fake_registry(load_cases()[23] | {'no_plan': True})
    result = execute('lich_tai_kham_tiep_theo', CTX, EP, NOW, tools)
    assert result.ok and result.data == {'trang_thai': 'chua_co_lich'}
    assert [c[0] for c in calls] == ['get_episode_info']
    calls.clear()
    assert execute('navigate:plan', CTX, EP, NOW, tools).data == {'tab': 'plan'}
    assert calls == []


def test_episode_ended_precedes_no_plan():
    tools, calls = fake_registry(load_cases()[0] | {'no_plan': True, 'episode': {'trang_thai': 'da_ket_thuc'}})
    assert execute('xac_nhan_uong_thuoc', CTX, EP, NOW, tools).fallback_reason == 'episode_ended'
    assert [c[0] for c in calls] == ['get_episode_info']


def test_real_ctx_and_local_date_forwarded_evidence_preserved():
    case = load_cases()[0]
    tools, calls = fake_registry(case)
    ev = Evidence('ke_hoach', 'plan-id', 'Nguồn thử.', 'v1')
    tools.get('get_active_plan').run = lambda args, ctx: ToolResult('get_active_plan', True, {'noi_dung': case['noi_dung']}, (ev,))
    result = execute(case['code'], CTX, EP, datetime.fromisoformat('2026-12-09T17:01:00+00:00'), tools)
    assert result.ok and result.evidence == (ev,)
    assert calls[0][1].ngay == date(2026, 12, 10)
    assert calls[0][1].ma_dot == EP and calls[0][2] is CTX


@pytest.mark.parametrize('failure', ['false', 'raise', 'permission'])
@pytest.mark.parametrize('tool_name', ['get_active_plan', 'get_medication_logs', 'get_episode_info'])
def test_errors_at_each_tool_fail_closed(tool_name, failure):
    tools, calls = fake_registry(load_cases()[0])
    tools.get(tool_name).case = load_cases()[0] | {'tool_failure': failure}
    result = execute('xac_nhan_uong_thuoc', CTX, EP, NOW, tools)
    assert not result.ok and result.fallback_reason == ('permission' if failure == 'permission' else 'tool_error')
    assert result.data == {} and result.text == '' and result.evidence == ()


def test_forbidden_from_real_service_is_permission(monkeypatch):
    from src.modules.care import service
    def deny(ctx, ma_dot):
        assert ctx is CTX and ma_dot == EP
        raise Forbidden('Không có quyền')
    monkeypatch.setattr(service, 'get_episode', deny)
    result = execute('lich_tai_kham_tiep_theo', CTX, EP, NOW, executor_tools())
    assert result.fallback_reason == 'permission' and result.data == {}


def test_episode_tool_uses_authorized_public_service(monkeypatch):
    from src.modules.care import service
    seen = []
    def get_episode(ctx, ma_dot):
        seen.append((ctx, ma_dot))
        return {'trang_thai': 'dang_theo_doi'}
    monkeypatch.setattr(service, 'get_episode', get_episode)
    assert GetEpisodeInfoTool().run(GetActivePlanArgs(ma_dot=EP), CTX).data == {'trang_thai': 'dang_theo_doi'}
    assert seen == [(CTX, EP)]


def test_missing_tool_malformed_data_and_naive_clock():
    assert execute('doi_chieu_thuoc_hom_nay', CTX, EP, NOW, ToolRegistry([])).fallback_reason == 'tool_error'
    for change in ({'noi_dung': None}, {'logs': None}):
        tools, _ = fake_registry(load_cases()[0] | change)
        assert execute('doi_chieu_thuoc_hom_nay', CTX, EP, NOW, tools).fallback_reason == 'tool_error'
    with pytest.raises(ValueError, match='múi giờ'):
        compute_doses_today({}, [], datetime(2026, 12, 10))


def test_number_check_detects_added_number():
    assert unexpected_numbers('Có 999 liều.', {'tong': 2}) == ['999']
    assert unexpected_numbers('Ngày 2026-12-10 lúc 08:00, 2 liều.', {'ngay': '2026-12-10', 'gio': '08:00', 'tong': 2}) == []
