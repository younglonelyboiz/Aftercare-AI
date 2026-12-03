"""A17 — Agentic Plan Cache (ADR-002).

KHUNG: `enabled=False` mặc định (chờ gate mục 6) → match luôn None (MISS),
store/record bỏ qua. Phần đã có: tính khóa, bind placeholder, abstraction
trace → template qua validator. Phần TODO: tra gần đúng bằng embedding,
điền slot khó bằng model nhỏ, lưu DB qua repository.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from datetime import date, timedelta
from typing import Any, Callable, Protocol

from src.core.security import AuthContext
from src.modules.assistant.planning.validator import PlanTemplateValidator, TemplateRejected
from src.modules.assistant.schemas import ExecutionPlan, ExecutionTrace, Intent, PlanStep, PlanTemplate

APPLICABLE_INTENTS = {Intent.KIEN_THUC_CHUNG, Intent.CA_NHAN_KE_HOACH}
TEMPLATE_SCHEMA_VERSION = "tpl-v1"


class PlanTemplateStore(Protocol):
    """Hiện thực ở planning/repository.py (bảng agent_plan_templates)."""

    def get_by_key(self, khoa_plan: str) -> PlanTemplate | None: ...
    def get_nearest(self, intent: Intent, keywords: list[str], versions: dict) -> PlanTemplate | None: ...
    def save(self, khoa_plan: str, template: PlanTemplate, task_keywords: list[str]) -> None: ...
    def record_outcome(self, template_id: uuid.UUID, success: bool) -> None: ...


SlotExtractor = Callable[[str, dict[str, Any]], dict[str, Any] | None]


def plan_key(intent: Intent, keywords: list[str] | tuple[str, ...], versions: dict[str, str]) -> str:
    kw = sorted({k.strip().lower() for k in keywords if k.strip()})
    raw = json.dumps({"i": intent.value, "k": kw, "v": versions}, sort_keys=True)
    return hashlib.sha256(raw.encode()).hexdigest()


class PlanCache:
    def __init__(
        self,
        store: PlanTemplateStore | None,
        validator: PlanTemplateValidator,
        versions: dict[str, str],
        *,
        enabled: bool = False,
        slot_extractor: SlotExtractor | None = None,
    ) -> None:
        self._store = store
        self._validator = validator
        self._versions = {**versions, "template_schema": TEMPLATE_SCHEMA_VERSION}
        self._enabled = enabled and store is not None
        self._extract_slots = slot_extractor or rule_slots

    @property
    def enabled(self) -> bool:
        return self._enabled

    def match(self, intent: Intent, keywords: tuple[str, ...]) -> PlanTemplate | None:
        if not self._enabled or intent not in APPLICABLE_INTENTS:
            return None
        try:
            t = self._store.get_by_key(plan_key(intent, keywords, self._versions))
            if t is None and keywords:  # ADR-002 bước 2: gần đúng theo embedding task_keywords
                t = self._store.get_nearest(intent, list(keywords), self._versions)
            return t
        except Exception:
            return None

    def bind(self, t: PlanTemplate, ctx: AuthContext, text: str) -> ExecutionPlan | None:
        """Điền {ctx.*} và {slot.*}. Bất kỳ lỗi nào → None (MISS)."""
        try:
            self._validator.validate(t.steps, t.slots)
            slots = self._extract_slots(text, t.slots)
            if slots is None or set(t.slots) - set(slots):
                return None  # TODO: thử model nhỏ qua A14 trước khi bỏ
            ctx_vals = {"ma_dot": ctx.ma_dot, "patient_id": ctx.patient_id, "user_id": ctx.user_id}
            steps = tuple(PlanStep(s.tool, {k: _fill(v, ctx_vals, slots) for k, v in s.args.items()}) for s in t.steps)
        except (TemplateRejected, KeyError):
            return None
        return ExecutionPlan(steps=steps, source="CACHE", template_id=t.id)

    def store_from_trace(self, trace: ExecutionTrace, intent: Intent, keywords: tuple[str, ...],
                         ctx: AuthContext, text: str = "") -> None:
        """Chỉ gọi khi plan từ PLANNER và lượt thành công (Output Guard đạt)."""
        if not self._enabled or trace.plan.source != "PLANNER" or intent not in APPLICABLE_INTENTS:
            return
        steps, slots = abstract_steps(trace.plan.steps, ctx, text)
        try:
            self._validator.validate(steps, slots)
        except TemplateRejected:
            return  # còn literal → không lưu
        tpl = PlanTemplate(id=uuid.uuid4(), intent=intent, steps=steps, slots=slots, versions=self._versions)
        try:
            self._store.save(plan_key(intent, keywords, self._versions), tpl, list(keywords))
        except Exception:
            pass

    def record_outcome(self, template_id: uuid.UUID | None, success: bool) -> None:
        if self._enabled and template_id is not None:
            try:
                self._store.record_outcome(template_id, success)
            except Exception:
                pass


SLOT_SPECS = {
    "cau_hoi": {"type": "text", "extract": "rule:cau_hoi"},
    "ngay": {"type": "date", "extract": "rule:relative_date"},
}
_REL_DAYS = {"hom kia": -2, "hom qua": -1, "ngay mai": 1, "hom nay": 0, "toi nay": 0, "sang nay": 0}


def _relative_date(text: str) -> date:
    from src.modules.assistant.guards.personal_reference import _fold

    s = _fold(text)
    for k, d in _REL_DAYS.items():
        if k in s:
            return date.today() + timedelta(days=d)
    return date.today()


def rule_slots(text: str, slots: dict[str, Any]) -> dict[str, Any]:
    """Điền slot bằng luật. Slot không biết cách điền → không đưa vào (bind sẽ MISS)."""
    out: dict[str, Any] = {}
    for name in slots:
        if name == "cau_hoi":
            out[name] = text
        elif name == "ngay":
            out[name] = _relative_date(text).isoformat()
    return out


def abstract_steps(steps: tuple[PlanStep, ...], ctx: AuthContext, text: str = "") -> tuple[tuple[PlanStep, ...], dict]:
    """Thay giá trị cụ thể bằng placeholder: id trong ctx → {ctx.*}, câu hỏi gốc → {slot.cau_hoi},
    ngày bằng ngày suy từ câu → {slot.ngay}. Literal khác giữ nguyên để validator từ chối."""
    reverse = {str(v): f"{{ctx.{k}}}" for k, v in
               {"ma_dot": ctx.ma_dot, "patient_id": ctx.patient_id, "user_id": ctx.user_id}.items() if v is not None}
    if text:
        reverse[text] = "{slot.cau_hoi}"
        reverse[_relative_date(text).isoformat()] = "{slot.ngay}"
    used: dict[str, Any] = {}
    out = []
    for s in steps:
        args = {}
        for k, v in s.args.items():
            nv = reverse.get(str(v), v)
            if isinstance(nv, str) and nv.startswith("{slot."):
                used[nv[6:-1]] = SLOT_SPECS[nv[6:-1]]
            args[k] = nv
        out.append(PlanStep(s.tool, args))
    return tuple(out), used


def _fill(val: Any, ctx_vals: dict[str, Any], slots: dict[str, Any]) -> Any:
    if isinstance(val, str) and val.startswith("{") and val.endswith("}"):
        scope, name = val[1:-1].split(".", 1)
        src = ctx_vals if scope == "ctx" else slots
        if src.get(name) is None:
            raise KeyError(name)
        return src[name]
    return val
