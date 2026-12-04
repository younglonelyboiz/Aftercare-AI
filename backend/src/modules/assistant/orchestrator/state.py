"""Trạng thái LangGraph cho một lượt chat (A09) và tập phụ thuộc tiêm vào các node."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Protocol, TypedDict

from src.core.security import AuthContext
from src.modules.assistant.guards.input_guard import InputGuard
from src.modules.assistant.guards.output_guard import OutputGuard
from src.modules.assistant.llm.gateway import ModelGateway
from src.modules.assistant.planning.executor import PlanExecutor
from src.modules.assistant.planning.plan_cache import PlanCache
from src.modules.assistant.planning.planner import Planner
from src.modules.assistant.schemas import (
    CacheLayerUsed, ChatReply, ChatTurn, ExecutionPlan, ExecutionTrace, Generation, GuardResult,
    IntentResult, PlanCacheStatus, PlanTemplate, SafetyStatus, SymptomExtraction,
)
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.cache.schemas import CacheHit, NormalizedQuery
from src.modules.cache.service import QueryCache


class ChatState(TypedDict, total=False):
    # vào
    ctx: AuthContext
    turn: ChatTurn
    started_at: float
    # A12
    intent_result: IntentResult
    # A16
    query: NormalizedQuery
    cache_hit: CacheHit | None
    cache_layer: CacheLayerUsed
    # A17 + planner
    template: PlanTemplate | None
    plan: ExecutionPlan | None
    plan_cache: PlanCacheStatus
    trace: ExecutionTrace | None
    # A14 / A15
    generation: Generation | None
    guard: GuardResult | None
    # ra
    response_text: str
    citations: tuple
    safety_status: SafetyStatus
    fallback_reason: str | None
    answer_ok: bool  # output_guard đạt -> finalize được ghi cache
    user_message_id: Any  # UUID tin nhắn bệnh nhân đã lưu trước khi chạy đồ thị (liên kết care_cases/observations)
    events: list[dict[str, Any]]  # sự kiện nghiệp vụ cần ghi care_events
    reply: ChatReply


class SymptomIntake(Protocol):
    """A04 + A06: lưu observation từ chat (nguon=chat, ai_trich_xuat) rồi sàng lọc. Trả câu phản hồi."""
    def submit(self, ctx: AuthContext, extraction: SymptomExtraction, raw_text: str,
               ma_tin_nhan: Any = None) -> str: ...


class CaseOpener(Protocol):
    """A07: mở care_cases khi policy yêu cầu (POL-SELFHARM, POL-MED-STOP) hoặc khẩn cấp."""
    def open(self, ctx: AuthContext, loai: str, uu_tien: str, ly_do: str, ma_tin_nhan: Any = None) -> None: ...


class ChatStore(Protocol):
    """A09 repository: lưu chat_messages kèm intent, cache_layer, plan_cache, guard_result, do_tre_ms."""
    def save_user_message(self, ctx: AuthContext, turn: ChatTurn) -> Any: ...  # trả UUID hoặc None
    def save_reply(self, ctx: AuthContext, turn: ChatTurn, reply: ChatReply) -> None: ...


class Messages(Protocol):
    """Thông điệp cố định đã duyệt (không qua LLM)."""
    def emergency(self, ctx: AuthContext) -> str: ...
    def refusal(self, rule_id: str) -> str: ...
    def fallback(self) -> str: ...
    def ask_more_symptoms(self, missing: tuple[str, ...]) -> str: ...
    def rescreen(self) -> str: ...  # câu trả lời gợi ý tình trạng nặng lên (OUT-RESCREEN)


@dataclass
class Deps:
    input_guard: InputGuard
    query_cache: QueryCache
    plan_cache: PlanCache
    planner: Planner
    executor: PlanExecutor
    registry: ToolRegistry
    gateway: ModelGateway
    output_guard: OutputGuard
    messages: Messages
    symptom_intake: SymptomIntake | None = None
    case_opener: CaseOpener | None = None
    store: ChatStore | None = None
    answer_prompt: Callable[[str, ExecutionTrace], str] | None = None
    versions: dict[str, str] = field(default_factory=dict)
