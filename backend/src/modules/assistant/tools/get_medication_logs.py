"""Tool: đọc log tick thuốc → `observation.service.list_medication_logs`."""
from __future__ import annotations

from datetime import date
from uuid import UUID

from pydantic import BaseModel, model_validator

from src.core.security import AuthContext
from src.modules.assistant.schemas import ToolResult

MAX_RANGE_DAYS = 31


class GetMedicationLogsArgs(BaseModel):
    ma_dot: UUID
    ngay: date | None = None
    from_date: date | None = None
    to_date: date | None = None

    @model_validator(mode="after")
    def _check_range(self):
        if self.ngay and (self.from_date or self.to_date):
            raise ValueError("dùng ngay hoặc from_date/to_date, không dùng cả hai")
        if self.from_date and self.to_date:
            if self.from_date > self.to_date:
                raise ValueError("from_date phải trước hoặc bằng to_date")
            if (self.to_date - self.from_date).days >= MAX_RANGE_DAYS:
                raise ValueError(f"khoảng ngày tối đa {MAX_RANGE_DAYS} ngày")
        return self


class GetMedicationLogsTool:
    name = "get_medication_logs"
    description = ("Đọc các lần ghi nhận uống/xịt thuốc của đợt. Một ngày: ngay (YYYY-MM-DD). "
                   "Một khoảng: from_date và to_date (YYYY-MM-DD, tối đa 31 ngày).")
    args_schema = GetMedicationLogsArgs

    def run(self, args: GetMedicationLogsArgs, ctx: AuthContext) -> ToolResult:
        from src.modules.observation import service as obs_service

        logs = obs_service.list_medication_logs(ctx, args.ma_dot, args.ngay,
                                                tu_ngay=args.from_date, den_ngay=args.to_date)
        return ToolResult(self.name, ok=True, data=logs)
