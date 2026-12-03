"""Lắp ráp ChatOrchestrator với component thật. Cờ cache/plan cache lấy từ Settings (mặc định tắt)."""
from __future__ import annotations

from src.core.security import AuthContext
from src.modules.assistant import messages as msg
from src.modules.assistant.orchestrator.state import Deps
from src.modules.assistant.guards.input_guard import InputGuard
from src.modules.assistant.guards.output_guard import OutputGuard
from src.modules.assistant.guards.policy_checker import PolicyChecker
from src.modules.assistant.orchestrator import ChatOrchestrator
from src.modules.assistant.planning.executor import PlanExecutor
from src.modules.assistant.planning.plan_cache import PlanCache
from src.modules.assistant.planning.planner import PROMPT_VERSION, Planner
from src.modules.assistant.planning.validator import PlanTemplateValidator
from src.modules.assistant.tools.registry import ToolRegistry, default_registry
from src.modules.cache.l1_redis import RedisExactCache
from src.modules.cache.l2_pgvector import PgSemanticCache
from src.modules.cache.service import QueryCache


class ApprovedMessages:
    """Thông điệp cố định đã duyệt, chép nguyên văn từ hệ thống cũ (messages.py)."""

    def emergency(self, ctx: AuthContext) -> str:
        return msg.build_emergency_response({})  # TODO: truyền kế hoạch của đợt để điền thuốc cắt cơn

    def refusal(self, rule_id: str) -> str:
        return msg.refusal_for(rule_id)

    def fallback(self) -> str:
        return msg.SAFE_FALLBACK_MESSAGE

    def ask_more_symptoms(self, missing: tuple[str, ...]) -> str:
        # TODO: câu hỏi lại theo trường còn thiếu; tạm gợi ý dùng form triệu chứng
        return "Bạn vui lòng mô tả rõ hơn triệu chứng hoặc điền phiếu triệu chứng trong ứng dụng."


class ServiceCaseOpener:
    """A07 qua cases.service (module khác chỉ gọi service)."""

    def open(self, ctx: AuthContext, loai: str, uu_tien: str, ly_do: str) -> None:
        from src.modules.cases import service as cases_service
        cases_service.open_case(ctx, loai, uu_tien, ly_do)


class ServiceSymptomIntake:
    """A04 → A06: lưu observation từ chat rồi sàng lọc tất định."""

    def submit(self, ctx: AuthContext, extraction, raw_text: str) -> str:
        from src.modules.observation import service as obs_service
        out = obs_service.submit_from_chat(ctx, extraction.du_lieu, raw_text)
        sr = (out or {}).get("screening") or {}
        guide = sr.get("huong_dan") or {}
        steps = guide.get("cac_buoc") or []
        return "\n".join([guide.get("tieu_de", "Đã ghi nhận triệu chứng."), *steps])


class DbChatStore:
    """Lưu cặp tin nhắn bệnh nhân + trợ lý vào chat_messages."""

    def save_turn(self, ctx: AuthContext, turn, reply) -> None:
        from src.core.db import UnitOfWork
        from src.modules.assistant import repository as repo
        if turn.conversation_id is None:
            return
        with UnitOfWork() as uow:
            repo.add_user_message(uow.session, turn.conversation_id, turn.text)
            repo.add_reply(uow.session, turn.conversation_id, reply)


def _cache_output_check(output_guard: OutputGuard):
    """A15 chạy lại trên câu trả lời đã cache, đối chiếu nội dung chunk HIỆN HÀNH (C4-CODE: QueryCache → OutputGuard)."""
    def check(cand) -> bool:
        from src.modules.knowledge import service as knowledge_service
        ids = list((cand.source_snapshot or {}).get("chunks", {}))
        if not ids:
            return False
        try:
            evidence = knowledge_service.evidence_for(ids)
        except Exception:
            return False
        g = output_guard.check(cand.response, evidence)
        return g.passed and "OUT-RESCREEN" not in g.rule_ids
    return check


def build_orchestrator(gateway=None, registry: ToolRegistry | None = None) -> ChatOrchestrator:
    from src.core.config import get_settings
    from src.modules.assistant.llm.gateway import LLMGateway
    from src.modules.knowledge import service as knowledge_service

    s = get_settings()
    registry = registry or default_registry()
    gateway = gateway or LLMGateway()
    versions = {"tools": ToolRegistry.VERSION, "planner": PROMPT_VERSION}
    output_guard = OutputGuard()
    plan_store = None
    if s.PLAN_CACHE_ENABLED:
        from src.modules.assistant.planning.repository import DbPlanTemplateStore
        plan_store = DbPlanTemplateStore()
    deps = Deps(
        input_guard=InputGuard(PolicyChecker(), gateway),
        query_cache=QueryCache(
            [RedisExactCache(), PgSemanticCache(threshold=s.CACHE_L2_THRESHOLD)], enabled=s.CACHE_ENABLED,
            snapshot_validator=knowledge_service.is_snapshot_valid,
            output_check=_cache_output_check(output_guard)),
        plan_cache=PlanCache(plan_store, PlanTemplateValidator([t.name for t in registry.specs()]),
                             versions, enabled=s.PLAN_CACHE_ENABLED),
        planner=Planner(gateway), executor=PlanExecutor(registry), registry=registry,
        gateway=gateway, output_guard=output_guard, messages=ApprovedMessages(),
        versions=versions,
        symptom_intake=ServiceSymptomIntake(), case_opener=ServiceCaseOpener(), store=DbChatStore(),
    )
    return ChatOrchestrator(deps)
