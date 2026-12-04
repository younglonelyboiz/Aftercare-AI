"""Tool: đọc log tick thuốc → `observation.service.list_medication_logs`."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from src.core.security import AuthContext
from src.modules.assistant.schemas import ToolResult


class GetMedicationLogsArgs(BaseModel):
    ma_dot: UUID
    ngay: date | None = None


class GetMedicationLogsTool:
    name = "get_medication_logs"
    description = "Đọc các lần tick uống/xịt thuốc của đợt, lọc theo ngày nếu có."
    args_schema = GetMedicationLogsArgs

    def run(self, args: GetMedicationLogsArgs, ctx: AuthContext) -> ToolResult:
        from src.modules.observation import service as obs_service

        logs = obs_service.list_medication_logs(ctx, args.ma_dot, args.ngay)
        return ToolResult(self.name, ok=True, data=logs)
