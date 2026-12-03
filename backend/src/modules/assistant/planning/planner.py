"""Planner: LLM lập kế hoạch các bước tool khi plan cache MISS.

KHUNG: chưa gọi LLM. Tạm dùng kế hoạch mặc định tất định theo intent để
pipeline chạy được đầu-cuối. TODO: prompt planner trong prompts/planner.md,
gọi ModelGateway, parse JSON → ExecutionPlan, kiểm tra tool ∈ registry.
"""
from __future__ import annotations

from src.core.security import AuthContext
from src.modules.assistant.schemas import ExecutionPlan, Intent, PlanStep
from src.modules.assistant.tools.base import ToolSpec

PROMPT_VERSION = "planner-v0"


class Planner:
    def __init__(self, gateway=None) -> None:
        self._gateway = gateway

    def plan(self, text: str, intent: Intent, ctx: AuthContext, tools: list[ToolSpec]) -> ExecutionPlan:
        names = {t.name for t in tools}
        steps: list[PlanStep] = []
        if intent == Intent.CA_NHAN_KE_HOACH and ctx.ma_dot and "get_active_plan" in names:
            steps.append(PlanStep("get_active_plan", {"ma_dot": str(ctx.ma_dot)}))
        if "search_knowledge" in names:
            steps.append(PlanStep("search_knowledge", {"query": text}))
        return ExecutionPlan(steps=tuple(steps), source="PLANNER")
