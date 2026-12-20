"""Đối tượng giá trị của pipeline AI (C4-CODE mục 1, "Đối tượng giá trị").

Tất cả đều bất biến. `ChatReply` ánh xạ 1-1 vào các cột `chat_messages`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Literal
from uuid import UUID


class Intent(str, Enum):
    KHAN_CAP = "khan_cap"
    BAO_TRIEU_CHUNG = "bao_trieu_chung"
    CA_NHAN_KE_HOACH = "ca_nhan_ke_hoach"
    KIEN_THUC_CHUNG = "kien_thuc_chung"
    NGOAI_PHAM_VI = "ngoai_pham_vi"


class SafetyStatus(str, Enum):
    """Khớp CHECK chat_messages.trang_thai_an_toan. Khẩn cấp thể hiện qua intent=khan_cap."""
    DUOC_PHEP = "DUOC_PHEP"
    CAN_LAM_RO = "CAN_LAM_RO"
    BI_CHAN = "BI_CHAN"
    LOI_KIEM_TRA = "LOI_KIEM_TRA"


class CacheLayerUsed(str, Enum):
    L1 = "L1"
    L2 = "L2"
    MISS = "MISS"
    BO_QUA = "BO_QUA"


class PlanCacheStatus(str, Enum):
    HIT = "HIT"
    MISS = "MISS"
    BO_QUA = "BO_QUA"


# ---------- A12 ----------

@dataclass(frozen=True)
class PolicyHit:
    rule_id: str  # POL-SELFHARM, POL-INJECT, ...
    action: Literal["BLOCK"] = "BLOCK"
    mo_ho_so: bool = False
    uu_tien: str | None = None  # KHAN | CAO


@dataclass(frozen=True)
class IntentResult:
    intent: Intent
    policy_hits: tuple[PolicyHit, ...] = ()
    task_keywords: tuple[str, ...] = ()
    is_emergency: bool = False
    safety_status: SafetyStatus = SafetyStatus.DUOC_PHEP
    # Tín hiệu tất định độc lập với intent (guards/personal_reference.py):
    # True → không dùng query cache, plan luôn có get_active_plan.
    personal_ref: bool = False
    red_flags: tuple[str, ...] = ()  # nhóm cờ đỏ lexicon khớp (guards/red_flags.py)
    degraded: bool = False  # classifier LLM lỗi và không có cờ đỏ → orchestrator fallback

    @property
    def blocked(self) -> bool:
        return any(h.action == "BLOCK" for h in self.policy_hits)


@dataclass(frozen=True)
class SymptomExtraction:
    """Dữ liệu trích từ chat, khóa theo `fields` của screening/asthma_v1.yaml."""
    du_lieu: dict[str, Any]
    missing_fields: tuple[str, ...] = ()


# ---------- Tool / plan ----------

@dataclass(frozen=True)
class Evidence:
    kind: Literal["tai_lieu", "ke_hoach"]
    ref_id: str
    text: str
    hash: str


@dataclass(frozen=True)
class ToolResult:
    tool: str
    ok: bool
    data: Any = None
    evidence: tuple[Evidence, ...] = ()
    error: str | None = None


@dataclass(frozen=True)
class PlanStep:
    tool: str
    args: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class ExecutionPlan:
    steps: tuple[PlanStep, ...]
    source: Literal["RULE", "CACHE", "PLANNER"]  # v1 chỉ dùng RULE
    template_id: UUID | None = None


@dataclass(frozen=True)
class PlanTemplate:
    """Template chỉ chứa placeholder `{ctx.*}` / `{slot.*}`, không chứa dữ liệu bệnh nhân."""
    id: UUID
    intent: Intent
    steps: tuple[PlanStep, ...]
    slots: dict[str, Any]
    versions: dict[str, str]


@dataclass(frozen=True)
class ExecutionTrace:
    plan: ExecutionPlan
    results: tuple[ToolResult, ...]

    @property
    def evidence(self) -> tuple[Evidence, ...]:
        return tuple(e for r in self.results for e in r.evidence)

    @property
    def ok(self) -> bool:
        return all(r.ok for r in self.results)


# ---------- A14 / A15 ----------

@dataclass(frozen=True)
class Generation:
    text: str
    model: str
    trace_id: str | None = None


@dataclass(frozen=True)
class Citation:
    ref_id: str
    kind: Literal["tai_lieu", "ke_hoach"]
    snippet: str = ""
    # Thông tin để frontend mở đúng PDF / trang (lấy từ bảng chunk); None với kế hoạch hoặc khi không tra được.
    document_tag: str | None = None
    document_name: str | None = None
    pdf_page: int | None = None


@dataclass(frozen=True)
class GuardResult:
    passed: bool
    rule_ids: tuple[str, ...] = ()
    rewritten_text: str | None = None
    used_ref_ids: tuple[str, ...] = ()  # evidence thực sự đỡ câu trả lời; rỗng = không xác định (dùng tất cả)


# ---------- vào / ra của một lượt ----------

@dataclass(frozen=True)
class ChatTurn:
    conversation_id: UUID | None
    text: str
    action: str | None = None  # action_type do nút thao tác gửi thẳng (không qua classify), chỉ trong whitelist


@dataclass(frozen=True)
class ChatReply:
    text: str
    intent: Intent | None
    citations: tuple[Citation, ...] = ()
    cache_layer: CacheLayerUsed = CacheLayerUsed.BO_QUA
    plan_cache: PlanCacheStatus = PlanCacheStatus.BO_QUA
    guard_result: dict[str, Any] = field(default_factory=dict)
    safety_status: SafetyStatus = SafetyStatus.DUOC_PHEP
    latency_ms: int = 0
    ai_trace_id: str | None = None
    # Trường có cấu trúc cho khung chat (không lưu DB): nút gợi ý {label, text | action_type} và thẻ thao tác.
    suggestions: tuple[dict[str, Any], ...] = ()
    action_card: dict[str, Any] | None = None
