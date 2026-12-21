"""Tool Registry: allowlist + schema tham số. Đổi danh sách tool thì tăng VERSION (khóa plan cache đổi theo)."""
from __future__ import annotations

from src.modules.assistant.tools.base import Tool, ToolSpec


class UnknownToolError(KeyError):
    """Planner/template gọi tool ngoài allowlist → fallback."""


class ToolRegistry:
    VERSION = "tools-v2"  # v2: thêm get_checkin_history

    def __init__(self, tools: list[Tool]) -> None:
        self._tools = {t.name: t for t in tools}

    def get(self, name: str) -> Tool:
        try:
            return self._tools[name]
        except KeyError:
            raise UnknownToolError(name) from None

    def has(self, name: str) -> bool:
        return name in self._tools

    def specs(self) -> list[ToolSpec]:
        return [ToolSpec(t.name, t.description, t.args_schema.model_json_schema()) for t in self._tools.values()]


def default_registry() -> ToolRegistry:
    from src.modules.assistant.tools.get_active_plan import GetActivePlanTool
    from src.modules.assistant.tools.get_checkin_history import GetCheckinHistoryTool
    from src.modules.assistant.tools.get_medication_logs import GetMedicationLogsTool
    from src.modules.assistant.tools.search_knowledge import SearchKnowledgeTool

    return ToolRegistry([GetActivePlanTool(), GetMedicationLogsTool(), GetCheckinHistoryTool(), SearchKnowledgeTool()])
