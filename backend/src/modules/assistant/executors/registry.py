"""Registry executor độc lập, không nối vào orchestrator hoặc ghi dữ liệu."""
from dataclasses import dataclass
from datetime import datetime
from types import MappingProxyType
from typing import Callable

from src.core.errors import Forbidden
from src.modules.assistant.executors.follow_up import GetEpisodeInfoTool, compute_follow_up, render_follow_up
from src.modules.assistant.executors.medication import (
    compute_doses_today, compute_medication_action, compute_medication_list,
    compute_missing_doses, local_now, render_medication,
)
from src.modules.assistant.executors.navigate import NAVIGATE_TABS, compute_navigate
from src.modules.assistant.executors.types import ExecutorResult
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.get_active_plan import GetActivePlanTool
from src.modules.assistant.tools.get_medication_logs import GetMedicationLogsTool
from src.modules.assistant.tools.registry import ToolRegistry


@dataclass(frozen=True)
class ExecutorSpec:
    kind: str
    compute: Callable
    needs_plan: bool = False
    needs_logs: bool = False
    needs_episode: bool = False


REGISTRY = MappingProxyType({
    'doi_chieu_thuoc_hom_nay': ExecutorSpec('TEMPLATE', compute_doses_today, True, True),
    'thuoc_con_thieu_hom_nay': ExecutorSpec('TEMPLATE', compute_missing_doses, True, True),
    'danh_sach_thuoc_ke_hoach': ExecutorSpec('TEMPLATE', compute_medication_list, True),
    'lich_tai_kham_tiep_theo': ExecutorSpec('TEMPLATE', compute_follow_up, needs_episode=True),
    'xac_nhan_uong_thuoc': ExecutorSpec('ACTION', compute_medication_action, True, True, True),
    **{code: ExecutorSpec('ACTION', compute_navigate) for code in NAVIGATE_TABS},
})


def executor_tools() -> ToolRegistry:
    """Registry mới; giữ nguyên allowlist của planner hiện hành."""
    from src.modules.assistant.tools.get_checkin_history import GetCheckinHistoryTool
    return ToolRegistry([GetActivePlanTool(), GetMedicationLogsTool(), GetEpisodeInfoTool(), GetCheckinHistoryTool()])


def compute_data(code: str, noi_dung: dict, logs: list, episode: dict, now: datetime, ma_dot) -> dict:
    """Điều phối hàm thuần, dùng chung cho lớp chạy và bộ đo."""
    spec = REGISTRY[code]
    if code in NAVIGATE_TABS:
        return spec.compute(code)
    if spec.needs_episode and not spec.needs_plan:
        return spec.compute(episode, now)
    if code == 'xac_nhan_uong_thuoc':
        return spec.compute(noi_dung, logs, now, ma_dot)
    if spec.needs_logs:
        return spec.compute(noi_dung, logs, now)
    return spec.compute(noi_dung, now)


def render_text(code: str, data: dict) -> str:
    """Văn bản của thẻ điều hướng để trống, UI sử dụng tab trong data."""
    if code in NAVIGATE_TABS:
        return ''
    if code == 'lich_tai_kham_tiep_theo':
        return render_follow_up(data)
    return render_medication(code, data)


def execute(code: str, ctx, ma_dot, now: datetime, tools: ToolRegistry | None = None) -> ExecutorResult:
    """Gọi tool bằng ctx thật; mọi lỗi đều trở về fallback không kèm dữ liệu riêng tư."""
    spec = REGISTRY.get(code)
    def fail(reason):
        return ExecutorResult(False, spec.kind if spec else None, code, fallback_reason=reason)
    if spec is None:
        return fail('unsupported')
    evidence = []
    try:
        registry = tools if tools is not None else executor_tools()
        def read(name, **kwargs):
            tool = registry.get(name)
            result = tool.run(tool.args_schema.model_validate(kwargs), ctx)
            if not result.ok:
                raise RuntimeError('Tool không thành công')
            evidence.extend(result.evidence)
            return result.data
        episode = read('get_episode_info', ma_dot=ma_dot) if spec.needs_episode else {}
        if spec.needs_episode and not isinstance(episode, dict):
            raise ValueError('Thiếu thông tin đợt')
        if code == 'xac_nhan_uong_thuoc' and episode.get('trang_thai') == 'da_ket_thuc':
            return fail('episode_ended')
        plan = read('get_active_plan', ma_dot=ma_dot) if spec.needs_plan else None
        if spec.needs_plan and plan is None:
            return fail('no_plan')
        nd = plan['noi_dung'] if spec.needs_plan else {}
        if not isinstance(nd, dict):
            raise ValueError('Nội dung kế hoạch không hợp lệ')
        logs = read('get_medication_logs', ma_dot=ma_dot, ngay=local_now(now).date()) if spec.needs_logs else []
        if not isinstance(logs, list):
            raise ValueError('Log thuốc không hợp lệ')
        data = compute_data(code, nd, logs, episode, now, ma_dot)
        return ExecutorResult(True, spec.kind, code, data, render_text(code, data), tuple(evidence))
    except (ToolPermissionError, Forbidden):
        return fail('permission')
    except Exception:
        return fail('tool_error')
