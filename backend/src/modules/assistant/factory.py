"""Lắp ráp ChatOrchestrator với component thật. Cờ query cache lấy từ Settings (mặc định tắt)."""
from __future__ import annotations

from functools import lru_cache

from src.core.security import AuthContext
from src.modules.assistant import messages as msg
from src.modules.assistant.orchestrator.state import Deps
from src.modules.assistant.guards.input_guard import InputGuard
from src.modules.assistant.guards.output_guard import OutputGuard
from src.modules.assistant.guards.policy_checker import PolicyChecker
from src.modules.assistant.orchestrator import ChatOrchestrator
from src.modules.assistant.planning.executor import PlanExecutor
from src.modules.assistant.planning.planner import PROMPT_VERSION
from src.modules.assistant.tools.registry import ToolRegistry, default_registry
from src.modules.cache.l1_redis import RedisExactCache
from src.modules.cache.l2_pgvector import PgSemanticCache
from src.modules.cache.seeds import SeedCache
from src.modules.cache.service import QueryCache


class ApprovedMessages:
    """Thông điệp cố định đã duyệt (messages.py), không qua LLM."""

    def emergency(self, ctx: AuthContext) -> str:
        """Điền thuốc cắt cơn và hướng dẫn vùng đỏ từ kế hoạch đã duyệt của đợt; lỗi -> bản mặc định."""
        plan, name = None, None
        try:
            from src.core.db import UnitOfWork
            from src.modules.care import service as care_service
            from src.modules.identity import service as identity_service
            with UnitOfWork() as uow:
                if ctx.ma_dot is not None:
                    plan = care_service.get_active_plan_internal(uow.session, ctx.ma_dot)
                if ctx.patient_id is not None:
                    name = (identity_service.patient_brief(uow.session, ctx.patient_id) or {}).get("ho_ten")
        except Exception:
            pass  # không để lỗi DB chặn thông điệp khẩn: dùng bản mặc định
        return msg.build_emergency_response(msg.plan_profile(plan, name))

    def refusal(self, rule_id: str) -> str:
        return msg.refusal_for(rule_id)

    def fallback(self) -> str:
        return msg.SAFE_FALLBACK_MESSAGE

    def ask_more_symptoms(self, missing: tuple[str, ...]) -> str:
        return msg.ask_more_message(missing or msg.SCREEN_MIN_FIELDS)


class ServiceCaseOpener:
    """A07 qua cases.service (module khác chỉ gọi service)."""

    def open(self, ctx: AuthContext, loai: str, uu_tien: str, ly_do: str, ma_tin_nhan=None) -> None:
        from src.modules.cases import service as cases_service
        cases_service.open_case(ctx, loai, uu_tien, ly_do, ma_tin_nhan=ma_tin_nhan)


class ServiceSymptomIntake:
    """A04 → A06: lưu observation từ chat (trỏ về tin nhắn gốc) rồi sàng lọc tất định."""

    def submit(self, ctx: AuthContext, extraction, raw_text: str, ma_tin_nhan=None) -> str:
        from src.modules.observation import service as obs_service
        out = obs_service.submit_from_chat(ctx, extraction.du_lieu, raw_text, ma_tin_nhan_goc=ma_tin_nhan)
        sr = (out or {}).get("screening") or {}
        guide = sr.get("huong_dan") or {}
        text = "\n".join([guide.get("tieu_de", "Đã ghi nhận triệu chứng."), *(guide.get("cac_buoc") or [])])
        if sr.get("ket_qua") == "CHUA_DU_DU_LIEU":
            text += "\n\n" + msg.ask_more_message(msg.missing_screen_fields(extraction.du_lieu))
        return text


class DbChatStore:
    """Lưu tin nhắn bệnh nhân (trước khi chạy đồ thị) và câu trả lời (ở finalize) vào chat_messages."""

    def save_user_message(self, ctx: AuthContext, turn):
        from src.core.db import UnitOfWork
        from src.modules.assistant import repository as repo
        if turn.conversation_id is None:
            return None
        with UnitOfWork() as uow:
            m = repo.add_user_message(uow.session, turn.conversation_id, turn.text)
            return m.ma

    def save_reply(self, ctx: AuthContext, turn, reply) -> None:
        from src.core.db import UnitOfWork
        from src.modules.assistant import repository as repo
        if turn.conversation_id is None:
            return
        from src.modules.assistant import realtime, staff_chat
        with UnitOfWork() as uow:
            repo.add_reply(uow.session, turn.conversation_id, reply)
            # Tab khác của bệnh nhân (và nhân viên nếu hội thoại đang trao đổi theo hồ sơ) tải lại sau khi commit.
            realtime.notify_new_message(uow.session, ma_hoi_thoai=turn.conversation_id,
                                        ma_ho_so=staff_chat.active_case_for_conversation(uow.session,
                                                                                         turn.conversation_id))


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
        return g.passed
    return check


def build_orchestrator(gateway=None, registry: ToolRegistry | None = None) -> ChatOrchestrator:
    from src.core.config import get_settings
    from src.modules.assistant.executors.registry import executor_tools
    from src.modules.assistant.llm.gateway import LLMGateway
    from src.modules.assistant.planning.agent import AgentLoop
    from src.modules.assistant.planning.planner import Planner
    from src.modules.knowledge import service as knowledge_service
    from src.workers import demo_clock

    s = get_settings()
    registry = registry or default_registry()
    gateway = gateway or LLMGateway()
    # Giữ nguyên khóa "planner" để không làm vô hiệu các mục query cache đã có (khóa cache gồm versions).
    versions = {"tools": ToolRegistry.VERSION, "planner": PROMPT_VERSION}
    output_guard = OutputGuard()
    deps = Deps(
        input_guard=InputGuard(PolicyChecker(), gateway, model=getattr(gateway, "fast_model", lambda: None)()),
        query_cache=QueryCache(
            [RedisExactCache(), PgSemanticCache(threshold=s.CACHE_L2_THRESHOLD)], enabled=s.CACHE_ENABLED,
            snapshot_validator=knowledge_service.is_snapshot_valid,
            output_check=_cache_output_check(output_guard)),
        executor=PlanExecutor(registry), registry=registry,
        gateway=gateway, output_guard=output_guard, messages=ApprovedMessages(),
        versions=versions,
        symptom_intake=ServiceSymptomIntake(), case_opener=ServiceCaseOpener(), store=DbChatStore(),
        # Seed cache L1 / L2 (chỉ nội dung seed, không ghi). Cùng cờ CACHE_ENABLED và ngưỡng CACHE_L2_THRESHOLD.
        seed_cache=SeedCache(enabled=s.CACHE_ENABLED, threshold=s.CACHE_L2_THRESHOLD),
        clock=demo_clock.now,  # executor nhận now từ đồng hồ demo (= giờ thật nếu chưa chỉnh)
        planner=Planner(gateway), planner_tools=executor_tools(),  # allowlist chỉ-đọc cho câu cá nhân ngoài danh sách
        agent=AgentLoop(gateway) if s.AGENT_MODE == "loop" else None,
        citation_meta=knowledge_service.citation_meta,
    )
    return ChatOrchestrator(deps)


@lru_cache
def free_text_extractor() -> InputGuard:
    """A12 cho ô "Triệu chứng khác" của check-in (observation.free_text): cùng prompt trích xuất với chat."""
    from src.modules.assistant.llm.gateway import LLMGateway
    gateway = LLMGateway()
    return InputGuard(PolicyChecker(), gateway, model=getattr(gateway, "fast_model", lambda: None)())
