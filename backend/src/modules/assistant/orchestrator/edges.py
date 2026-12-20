"""Hàm định tuyến tất định giữa các node (không gọi LLM)."""
from __future__ import annotations

from src.modules.assistant.orchestrator.state import ChatState
from src.modules.assistant.schemas import CacheLayerUsed, Intent

CANNED = "canned_reply"  # khẩn cấp / chính sách / fallback: thông điệp đã duyệt, không LLM


def _by_seed(s: ChatState) -> str:
    """Seed đã trúng (L1 / L2 / nút thao tác): ANSWER trả ngay; PLAN cần LLM soạn câu; TEMPLATE / ACTION chạy executor."""
    kind = s["seed"].kind
    if kind == "ANSWER":
        return "finalize"
    return "plan_tools" if kind == "PLAN" else "run_task"


def after_l1(s: ChatState) -> str:
    return _by_seed(s) if s.get("seed") is not None else "classify_input"


def after_classify(s: ChatState) -> str:
    ir = s["intent_result"]
    if ir.intent in (Intent.KHAN_CAP, Intent.NGOAI_PHAM_VI) or ir.is_emergency or ir.blocked or ir.degraded:
        return CANNED  # loại thông điệp chọn trong nodes.canned_kind
    if ir.intent == Intent.BAO_TRIEU_CHUNG:
        return "symptom_intake"
    if ir.intent == Intent.KIEN_THUC_CHUNG and ir.personal_ref:
        return "retrieve"  # câu chung có chỉ dấu cá nhân: không nhận answer chung, RAG kèm kế hoạch như cũ
    return "query_cache_lookup"  # L2 lọc loại entry theo intent (kien_thuc_chung / ca_nhan_ke_hoach)


def after_query_cache(s: ChatState) -> str:
    if s.get("seed") is not None:
        return _by_seed(s)
    if s["intent_result"].intent == Intent.CA_NHAN_KE_HOACH and s.get("cache_layer") == CacheLayerUsed.MISS:
        return "plan_tools"  # cá nhân ngoài danh sách: planner tự chọn tool chỉ-đọc + menu gợi ý
    return "retrieve"  # kiến thức chung MISS -> RAG; seed cache tắt -> luồng cũ cho cả câu cá nhân


def after_run_task(s: ChatState) -> str:
    if s.get("fallback_reason"):
        return CANNED
    return "finalize"  # TEMPLATE / ACTION không gọi LLM: không qua output_guard


def after_plan_tools(s: ChatState) -> str:
    if s.get("fallback_reason"):
        return CANNED
    if s.get("action_card") is not None:
        return "finalize"  # agent đề xuất thao tác web: câu viết sẵn + thẻ, không qua output_guard
    return "output_guard" if s.get("generation") is not None else "generate_answer"  # agent loop đã soạn câu


def after_retrieve(s: ChatState) -> str:
    return CANNED if s.get("fallback_reason") else "generate_answer"


def after_generate(s: ChatState) -> str:
    return CANNED if s.get("generation") is None else "output_guard"


def after_output_guard(s: ChatState) -> str:
    return CANNED if s.get("fallback_reason") else "finalize"
