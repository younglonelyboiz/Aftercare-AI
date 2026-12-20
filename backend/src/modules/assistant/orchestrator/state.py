"""Trạng thái LangGraph cho một lượt chat (A09) và tập phụ thuộc tiêm vào các node."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Callable, Protocol, TypedDict

from src.core.security import AuthContext
from src.modules.assistant.guards.input_guard import InputGuard
from src.modules.assistant.guards.output_guard import OutputGuard
from src.modules.assistant.llm.gateway import ModelGateway
from src.modules.assistant.planning.executor import PlanExecutor
from src.modules.assistant.schemas import (
    CacheLayerUsed, ChatReply, ChatTurn, ExecutionPlan, ExecutionTrace, Generation, GuardResult,
    IntentResult, SafetyStatus, SymptomExtraction,
)
from src.modules.assistant.tools.registry import ToolRegistry
from src.modules.cache.schemas import CacheHit, NormalizedQuery
from src.modules.cache.seeds import SeedCache, SeedEntry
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
    l1_checked: bool  # l1_lookup đã tra L1 và trượt
    cache_layer: CacheLayerUsed
    seed: SeedEntry | None  # seed TEMPLATE / PLAN / ACTION trúng L1 / L2 (hoặc nút thao tác) -> phần B
    # retrieve (v1: chọn tool theo luật)
    plan: ExecutionPlan | None
    trace: ExecutionTrace | None
    # A14 / A15
    generation: Generation | None
    guard: GuardResult | None
    # ra
    response_text: str
    citations: tuple
    safety_status: SafetyStatus
    fallback_reason: str | None
    answer_ok: bool  # output_guard đạt (finalize không ghi cache: cache chỉ chứa seed)
    suggestions: tuple[dict[str, Any], ...]  # nút gợi ý (câu cá nhân L2 MISS)
    planner: dict[str, Any]  # vết chọn tool: {used_llm, tools, source} (để đánh giá)
    action_card: dict[str, Any] | None  # thẻ thao tác (ACTION), frontend gọi REST API khi bệnh nhân bấm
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


def _default_clock() -> datetime:
    from src.modules.care.service import TZ
    return datetime.now(TZ)


def _default_run_task(code: str, ctx: AuthContext, ma_dot: Any, now: datetime):
    from src.modules.assistant.executors import execute
    return execute(code, ctx, ma_dot, now)


@dataclass
class Deps:
    input_guard: InputGuard
    query_cache: QueryCache  # Query Cache cũ (Redis + pgvector): giữ cho worker / eval, đồ thị không còn tra / ghi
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
    # Seed cache L1 / L2 (cache/seeds.py). None hoặc tắt -> luồng cũ: câu cá nhân đi retrieve (RAG + kế hoạch).
    seed_cache: SeedCache | None = None
    # executors.execute(code, ctx, ma_dot, now) cho TEMPLATE / ACTION; now lấy từ clock (đồng hồ demo).
    run_task: Callable[[str, AuthContext, Any, datetime], Any] = _default_run_task
    clock: Callable[[], datetime] = _default_clock
    # Planner tự chọn tool chỉ-đọc cho câu cá nhân L2 MISS (None -> rule_plan). planner_tools = allowlist chỉ-đọc
    # (None -> lọc get_active_plan / get_medication_logs / get_episode_info từ registry).
    planner: Any = None
    planner_tools: ToolRegistry | None = None
    # Agent loop (planning/agent.AgentLoop): khi có, thay Planner một lượt cho câu cá nhân L2 MISS.
    agent: Any = None
    # citation_meta(chunk_ids) -> {chunk_id: {document_tag, document_name, pdf_page}}; None -> trích dẫn chỉ có ref_id.
    citation_meta: Callable[[list[str]], dict] | None = None
