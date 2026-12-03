"""Tool: đọc kế hoạch chăm sóc đang hiệu lực của đợt → `care.service.get_active_plan`."""
from __future__ import annotations

from uuid import UUID

from pydantic import BaseModel

from src.core.security import AuthContext
from src.modules.assistant.schemas import Evidence, ToolResult


class GetActivePlanArgs(BaseModel):
    ma_dot: UUID


class GetActivePlanTool:
    name = "get_active_plan"
    description = "Đọc kế hoạch chăm sóc đã duyệt của đợt đang theo dõi (thuốc, giờ, ngưỡng, hướng dẫn)."
    args_schema = GetActivePlanArgs

    def run(self, args: GetActivePlanArgs, ctx: AuthContext) -> ToolResult:
        from src.modules.care import service as care_service  # chỉ import service (04 mục 5)

        plan = care_service.get_active_plan(ctx, args.ma_dot)  # service kiểm tra quyền, raise ToolPermissionError
        if plan is None:
            return ToolResult(self.name, ok=True, data=None)
        ev = Evidence(kind="ke_hoach", ref_id=str(plan["id"]), text=str(plan["noi_dung"]),
                      hash=str(plan.get("phien_ban", "")))
        return ToolResult(self.name, ok=True, data=plan, evidence=(ev,))
