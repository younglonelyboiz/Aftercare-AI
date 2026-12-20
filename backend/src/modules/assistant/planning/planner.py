"""Planner: lập kế hoạch các bước tool khi plan cache MISS (bước mà A17 tiết kiệm được).

- Có gateway: gọi LLM với prompts/planner.md, parse JSON, chỉ giữ bước có tool trong allowlist.
- Không có gateway (dev/test): kế hoạch theo luật (rule_plan).
- LLM lỗi / JSON hỏng / không bước hợp lệ: kế hoạch rỗng -> canned_reply + menu (không chạy get_active_plan mù).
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
        self.last_raw_empty = False  # LLM trả đúng danh sách bước rỗng (khác với lỗi)

    def plan(self, text: str, intent: Intent, ctx: AuthContext, tools: list[ToolSpec],
             today: str | None = None) -> ExecutionPlan:
        """today: ngày hiện tại (YYYY-MM-DD, đồng hồ demo) để LLM tính "hôm qua", "hôm kia"."""
        self.last_used_llm = False
        if self._gateway is None:
            return rule_plan(text, intent, ctx, tools)
        self.last_raw_empty = False
        try:
            steps = self._llm_steps(text, intent, ctx, tools, today)
        except Exception:
            steps = ()
        if not steps and self.last_raw_empty:
            # LLM trả đúng {"steps": []}: không tool nào có dữ liệu câu hỏi cần (tên bác sĩ, xét nghiệm...).
            # Không rơi về rule_plan, vì rule_plan luôn chạy get_active_plan rồi để LLM soạn câu từ dữ liệu không
            # liên quan (đo: tests/eval/run_planner_eval.py). Kế hoạch rỗng -> node trả canned_reply + menu.
            self.last_used_llm = True
            return ExecutionPlan(steps=(), source="PLANNER")
        if not steps:  # LLM lỗi / JSON hỏng / mọi bước ngoài allowlist -> canned_reply + menu, không chạy tool mù
            return ExecutionPlan(steps=(), source="PLANNER")
        self.last_used_llm = True
        return ExecutionPlan(steps=steps, source="PLANNER")

    def _llm_steps(self, text: str, intent: Intent, ctx: AuthContext, tools: list[ToolSpec],
                   today: str | None = None) -> tuple[PlanStep, ...]:
        from src.modules.assistant.guards.input_guard import _wrap, parse_json_object

        spec = "\n".join(f"- {t.name}: {t.description} args={json.dumps(t.args_schema.get('properties', {}), ensure_ascii=False)}"
                         for t in tools)
        system = (prompts.load("planner").replace("{tools}", spec).replace("{intent}", intent.value)
                  .replace("{has_episode}", "có" if ctx.ma_dot else "không")
                  .replace("{today}", today or "không rõ"))
        obj = parse_json_object(self._gateway.generate(_wrap(text), system=system, max_tokens=300,
                                                       timeout_s=self._timeout).text)
        allowed = {t.name for t in tools}
        self.last_raw_empty = isinstance(obj.get("steps"), list) and not obj["steps"]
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
