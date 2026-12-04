"""v1: chọn tool theo luật cố định (không gọi LLM).

Thay cho planner LLM + Plan Cache (ADR-002), vốn để dành cho hướng phát triển: với 3 tool hiện có,
lựa chọn luôn xác định được từ intent nên không cần LLM lập kế hoạch.

- Câu về bản thân (intent ca_nhan_ke_hoach HOẶC có chỉ dấu "của tôi"): đọc kế hoạch đang hiệu lực trước,
  để Output Guard có bằng chứng `ke_hoach` đối chiếu tên thuốc/liều.
- Mọi câu: tra tài liệu được duyệt (RAG).
`get_medication_logs` chỉ trả dữ liệu (không có evidence) nên chưa dùng cho câu trả lời ở v1.
"""
from __future__ import annotations

from typing import Iterable

from src.core.security import AuthContext
from src.modules.assistant.schemas import ExecutionPlan, Intent, IntentResult, PlanStep


def select_tools(text: str, ir: IntentResult, ctx: AuthContext, tool_names: Iterable[str]) -> ExecutionPlan:
    names = set(tool_names)
    steps: list[PlanStep] = []
    personal = ir.personal_ref or ir.intent == Intent.CA_NHAN_KE_HOACH
    if personal and ctx.ma_dot is not None and "get_active_plan" in names:
        steps.append(PlanStep("get_active_plan", {"ma_dot": str(ctx.ma_dot)}))
    if "search_knowledge" in names:
        steps.append(PlanStep("search_knowledge", {"query": text}))
    return ExecutionPlan(steps=tuple(steps), source="RULE")
