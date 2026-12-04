"""Hàm định tuyến tất định giữa các node (không gọi LLM)."""
from __future__ import annotations

from src.modules.assistant.orchestrator.state import ChatState
from src.modules.assistant.schemas import Intent

CANNED = "canned_reply"  # khẩn cấp / chính sách / fallback: thông điệp đã duyệt, không LLM


def after_classify(s: ChatState) -> str:
    ir = s["intent_result"]
    if ir.intent in (Intent.KHAN_CAP, Intent.NGOAI_PHAM_VI) or ir.is_emergency or ir.blocked or ir.degraded:
        return CANNED  # loại thông điệp chọn trong nodes.canned_kind
    if ir.intent == Intent.BAO_TRIEU_CHUNG:
        return "symptom_intake"
    if ir.intent == Intent.KIEN_THUC_CHUNG and not ir.personal_ref:
        return "query_cache_lookup"  # câu có chỉ dấu cá nhân không bao giờ chạm query cache
    return "plan_cache_match"  # ca_nhan_ke_hoach


def after_query_cache(s: ChatState) -> str:
    return "finalize" if s.get("cache_hit") else "plan_cache_match"


def after_plan_cache(s: ChatState) -> str:
    return "execute_plan" if s.get("plan") is not None else "plan"


def after_plan(s: ChatState) -> str:
    p = s.get("plan")
    return "execute_plan" if p is not None and p.steps else CANNED


def after_execute(s: ChatState) -> str:
    return CANNED if s.get("fallback_reason") else "generate_answer"


def after_generate(s: ChatState) -> str:
    return CANNED if s.get("generation") is None else "output_guard"


def after_output_guard(s: ChatState) -> str:
    return CANNED if s.get("fallback_reason") else "finalize"
