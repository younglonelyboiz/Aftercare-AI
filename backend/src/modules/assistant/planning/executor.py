"""PlanExecutor: chạy từng bước qua ToolRegistry, mỗi tool tự kiểm tra quyền."""
from __future__ import annotations

from src.core.security import AuthContext
from src.modules.assistant.schemas import ExecutionPlan, ExecutionTrace, ToolResult
from src.modules.assistant.tools.base import ToolPermissionError
from src.modules.assistant.tools.registry import ToolRegistry


class PlanExecutor:
    def __init__(self, registry: ToolRegistry) -> None:
        self._registry = registry

    def execute(self, plan: ExecutionPlan, ctx: AuthContext) -> ExecutionTrace:
        """UnknownToolError và ToolPermissionError được raise ra để node chuyển fallback."""
        results: list[ToolResult] = []
        for step in plan.steps:
            tool = self._registry.get(step.tool)  # ngoài allowlist → UnknownToolError
            args = tool.args_schema.model_validate(step.args)
            try:
                results.append(tool.run(args, ctx))
            except ToolPermissionError:
                raise
            except Exception as e:  # lỗi tool khác: ghi lại, dừng plan
                results.append(ToolResult(step.tool, ok=False, error=f"{type(e).__name__}: {e}"))
                break
        return ExecutionTrace(plan=plan, results=tuple(results))
