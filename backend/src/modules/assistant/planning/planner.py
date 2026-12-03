"""Planner: lập kế hoạch các bước tool khi plan cache MISS (bước mà A17 tiết kiệm được).

- Có gateway: gọi LLM với prompts/planner.md, parse JSON, chỉ giữ bước có tool trong allowlist.
- LLM lỗi / JSON hỏng / không bước hợp lệ / không có gateway: kế hoạch theo luật (rule_plan).
Tham số vẫn được PlanExecutor validate theo args_schema và mỗi tool tự kiểm tra quyền.
"""
from __future__ import annotations

import json

from src.core.security import AuthContext
from src.modules.assistant import prompts
from src.modules.assistant.schemas import ExecutionPlan, Intent, PlanStep
from src.modules.assistant.tools.base import ToolSpec

PROMPT_VERSION = "planner-v1"
MAX_STEPS = 3


def rule_plan(text: str, intent: Intent, ctx: AuthContext, tools: list[ToolSpec]) -> ExecutionPlan:
    names = {t.name for t in tools}
    steps: list[PlanStep] = []
    if intent == Intent.CA_NHAN_KE_HOACH and ctx.ma_dot and "get_active_plan" in names:
        steps.append(PlanStep("get_active_plan", {"ma_dot": str(ctx.ma_dot)}))
    if "search_knowledge" in names:
        steps.append(PlanStep("search_knowledge", {"query": text}))
    return ExecutionPlan(steps=tuple(steps), source="PLANNER")


class Planner:
    def __init__(self, gateway=None, *, timeout_s: float = 15.0) -> None:
        self._gateway = gateway
        self._timeout = timeout_s
        self.last_used_llm = False  # để đo/trace

    def plan(self, text: str, intent: Intent, ctx: AuthContext, tools: list[ToolSpec]) -> ExecutionPlan:
        self.last_used_llm = False
        if self._gateway is None:
            return rule_plan(text, intent, ctx, tools)
        try:
            steps = self._llm_steps(text, intent, ctx, tools)
        except Exception:
            steps = ()
        if not steps:
            return rule_plan(text, intent, ctx, tools)
        self.last_used_llm = True
        return ExecutionPlan(steps=steps, source="PLANNER")

    def _llm_steps(self, text: str, intent: Intent, ctx: AuthContext, tools: list[ToolSpec]) -> tuple[PlanStep, ...]:
        from src.modules.assistant.guards.input_guard import _wrap, parse_json_object

        spec = "\n".join(f"- {t.name}: {t.description} args={json.dumps(t.args_schema.get('properties', {}), ensure_ascii=False)}"
                         for t in tools)
        system = (prompts.load("planner").replace("{tools}", spec).replace("{intent}", intent.value)
                  .replace("{has_episode}", "có" if ctx.ma_dot else "không"))
        obj = parse_json_object(self._gateway.generate(_wrap(text), system=system, max_tokens=300,
                                                       timeout_s=self._timeout).text)
        allowed = {t.name for t in tools}
        out, seen = [], set()
        for raw in (obj.get("steps") or [])[:MAX_STEPS]:
            if not isinstance(raw, dict) or raw.get("tool") not in allowed or raw["tool"] in seen:
                continue
            args = {k: v for k, v in (raw.get("args") or {}).items()}
            if "ma_dot" in args:  # không tin mã đợt do LLM viết; luôn lấy từ ctx
                args["ma_dot"] = str(ctx.ma_dot) if ctx.ma_dot else None
            out.append(PlanStep(raw["tool"], args))
            seen.add(raw["tool"])
        return tuple(out)
