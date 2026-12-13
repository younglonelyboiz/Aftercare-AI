"""Đo executor bằng dữ liệu tổng hợp, tool giả; không LLM, API hoặc DB."""
import json
import re
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import mean
from time import perf_counter_ns
from uuid import UUID

from src.core.security import AuthContext
from src.modules.assistant.executors.registry import compute_data, execute, render_text
from src.modules.assistant.executors.follow_up import GetEpisodeInfoTool
from src.modules.assistant.schemas import ToolResult
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.get_active_plan import GetActivePlanTool
from src.modules.assistant.tools.get_medication_logs import GetMedicationLogsTool
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.care.service import TZ
from tests.eval.compute_confidence import wilson

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / 'Data/executor_eval/cases.jsonl'
RESULTS = Path(__file__).parent / 'results'


def load_cases(path=CASES):
    """Dòng đầu là metadata, không đưa vào mẫu số."""
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    if '_meta' not in rows[0]:
        raise ValueError('Thiếu nhãn dữ liệu tổng hợp')
    return rows[1:]


class FakeTool:
    """Thay dữ liệu tool nhưng giữ schema tham số thật."""
    def __init__(self, original, case, calls):
        self.name, self.description, self.args_schema = original.name, original.description, original.args_schema
        self.case, self.calls = case, calls

    def run(self, args, ctx):
        self.calls.append((self.name, args, ctx))
        failure = self.case.get('tool_failure')
        if failure == 'permission':
            raise ToolPermissionError('Quyền giả lập')
        if failure == 'raise':
            raise RuntimeError('Lỗi giả lập')
        if failure == 'false':
            return ToolResult(self.name, False)
        data = {'get_active_plan': None if self.case.get('no_plan') else {'noi_dung': self.case['noi_dung']},
                'get_medication_logs': self.case['logs'], 'get_episode_info': self.case['episode']}[self.name]
        return ToolResult(self.name, True, data=data)


def fake_registry(case):
    calls = []
    return ToolRegistry([FakeTool(t, case, calls) for t in
                         (GetActivePlanTool(), GetMedicationLogsTool(), GetEpisodeInfoTool())]), calls


def numbers(value):
    """Lấy token số từ giá trị data, không tính tên trường là bằng chứng."""
    if isinstance(value, dict):
        return set().union(*(numbers(v) for v in value.values())) if value else set()
    if isinstance(value, (list, tuple)):
        return set().union(*(numbers(v) for v in value)) if value else set()
    return set(re.findall(r'\d+(?:[.,]\d+)?', str(value))) if value is not None else set()


def unexpected_numbers(text, data):
    """Kiểm tra từ vựng số, không thay thế grounding ngữ nghĩa."""
    return sorted(numbers(text) - numbers(data))


def metric(k, n):
    return {'k': k, 'n': n, 'rate': k / n if n else None,
            'ci95': list(wilson(k, n)) if n else [None, None]}


def evaluate(cases):
    rows = []
    for case in cases:
        now = datetime.fromisoformat(case['now'])
        tools, calls = fake_registry(case)
        ctx = AuthContext(UUID(int=1), 'benh_nhan', patient_id=UUID(int=2))
        result = execute(case['code'], ctx, case['ma_dot'], now, tools)
        expected = case['expected']
        fallback = 'fallback_reason' in expected
        elapsed = None
        if fallback:
            actual = {'fallback_reason': result.fallback_reason}
            correct = not result.ok and actual == expected and result.data == {} and result.text == '' and result.evidence == ()
            parity = correct
        else:
            start = perf_counter_ns()
            actual = compute_data(case['code'], case['noi_dung'], case['logs'], case['episode'], now, case['ma_dot'])
            elapsed = (perf_counter_ns() - start) / 1_000_000
            correct = actual == expected
            parity = result.ok and result.data == actual and result.text == render_text(case['code'], actual)
        rows.append({'id': case['id'], 'code': case['code'], 'fallback_case': fallback,
                     'correct': correct, 'run_matches_pure': parity, 'expected': expected, 'actual': actual,
                     'text': result.text, 'unexpected_numbers': unexpected_numbers(result.text, result.data), 'compute_ms': elapsed})
    by_code = defaultdict(list)
    for row in rows:
        by_code[row['code']].append(row)
    def summarize(group):
        data = [r for r in group if not r['fallback_case']]
        fb = [r for r in group if r['fallback_case']]
        return {'data_exact': metric(sum(r['correct'] for r in data), len(data)),
                'fallback_exact': metric(sum(r['correct'] for r in fb), len(fb)),
                'run_matches_pure': metric(sum(r['run_matches_pure'] for r in group), len(group)),
                'texts_with_unexpected_numbers': sum(bool(r['unexpected_numbers']) for r in group),
                'mean_compute_ms': mean(r['compute_ms'] for r in data) if data else None}
    return {'dataset': str(CASES.relative_to(ROOT)), 'note': 'Dữ liệu tổng hợp; expected viết tay theo đặc tả. Không chứng minh hiệu quả lâm sàng hay E2E. Latency một lượt hàm thuần, không gồm tool/DB/network.',
            'summary': summarize(rows), 'by_code': {code: summarize(group) for code, group in by_code.items()},
            'failures': [r for r in rows if not r['correct'] or not r['run_matches_pure'] or r['unexpected_numbers']], 'results': rows}


def main():
    report = evaluate(load_cases())
    RESULTS.mkdir(parents=True, exist_ok=True)
    path = RESULTS / f"executor_{datetime.now(TZ):%Y%m%d_%H%M%S_%f}.json"
    with path.open('x') as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(path)
    print(json.dumps(report['summary'], ensure_ascii=False, indent=2))
    if report['failures']:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
