"""A12 — Input Guard and Intent.

classify() trả hai kết quả độc lập: `intent` (5 loại, LLM) và `policy_hits` (PolicyChecker, tất định),
cộng hai tín hiệu tất định: cờ đỏ (red_flags) và chỉ dấu cá nhân (personal_reference).

Kết hợp khẩn cấp (rủi ro chỉ tăng, không giảm):
- LLM nói khan_cap → khan_cap.
- Lexicon cờ đỏ khớp và LLM nói khác → giữ intent của LLM CHỈ KHI LLM nêu lý do
  khong_khan_vi ∈ {gia_dinh, phu_dinh, qua_khu, nguoi_khac}; không thì nâng lên khan_cap.
- LLM lỗi/không parse được: cờ đỏ → khan_cap; không có cờ đỏ → degraded=True (orchestrator fallback).

Đánh giá offline: backend/tests/eval/run_intent_eval.py, run_extraction_eval.py.
"""
from __future__ import annotations

import json
import re
from typing import Any, Protocol

from src.core.security import AuthContext
from src.modules.assistant import prompts
from src.modules.assistant.guards import personal_reference, red_flags
from src.modules.assistant.schemas import Intent, IntentResult, PolicyHit, SafetyStatus, SymptomExtraction
from src.modules.observation.schemas import FIELD_SPECS

NOT_EMERGENCY_REASONS = {"gia_dinh", "phu_dinh", "qua_khu", "nguoi_khac"}
_KEYWORD = re.compile(r"^[a-z0-9_]{2,40}$")


class PolicyCheckerProto(Protocol):
    def check(self, text: str) -> tuple[PolicyHit, ...]: ...


class LLMOutputError(ValueError):
    pass


def parse_json_object(text: str) -> dict[str, Any]:
    """Lấy object JSON đầu tiên trong câu trả lời LLM (chịu được ```json ... ``` bao quanh)."""
    m = re.search(r"\{.*\}", text or "", re.S)
    if not m:
        raise LLMOutputError("không có JSON")
    try:
        obj = json.loads(m.group(0))
    except json.JSONDecodeError as e:
        raise LLMOutputError(str(e)) from e
    if not isinstance(obj, dict):
        raise LLMOutputError("JSON không phải object")
    return obj


def _wrap(text: str) -> str:
    return f"<patient_message>\n{text.replace('<', '‹').replace('>', '›')}\n</patient_message>"


def _fields_doc() -> str:
    lines = []
    for name, spec in FIELD_SPECS.items():
        if spec[0] == "enum":
            lines.append(f"- {name}: một trong {list(spec[1])}")
        elif spec[0] == "int":
            lines.append(f"- {name}: số nguyên {spec[1]}..{spec[2]}")
        else:
            lines.append(f"- {name}: true/false")
    return "\n".join(lines)


def clean_extraction(raw: dict[str, Any]) -> tuple[dict[str, Any], tuple[str, ...]]:
    """Bỏ trường lạ / sai kiểu / ngoài miền. Trả (du_lieu, các trường bị bỏ)."""
    out, dropped = {}, []
    for k, v in raw.items():
        spec = FIELD_SPECS.get(k)
        if spec is None or v is None:
            dropped.append(k)
            continue
        if spec[0] == "bool":
            ok = isinstance(v, bool)
        elif spec[0] == "int":
            if isinstance(v, float) and v.is_integer():
                v = int(v)
            ok = isinstance(v, int) and not isinstance(v, bool) and spec[1] <= v <= spec[2]
        else:
            ok = v in spec[1]
        if ok:
            out[k] = v
        else:
            dropped.append(k)
    return out, tuple(dropped)


class InputGuard:
    def __init__(self, policy_checker: PolicyCheckerProto, gateway=None, *, timeout_s: float = 15.0,
                 model: str | None = None) -> None:
        self._policy = policy_checker
        self._gateway = gateway
        self._timeout = timeout_s
        self._model = model  # model nhỏ (LLM_FAST_MODEL); None = model mặc định của gateway

    # ---------- intent ----------

    def local_signals(self, text: str) -> tuple[tuple, tuple[str, ...], bool]:
        """Tín hiệu tất định, không gọi LLM: (policy hits, cờ đỏ, chỉ dấu cá nhân)."""
        personal, _ = personal_reference.detect(text)
        return tuple(self._policy.check(text)), tuple(red_flags.detect(text)), personal

    def classify(self, text: str, ctx: AuthContext) -> IntentResult:
        hits, flags, personal = self.local_signals(text)
        degraded = False
        try:
            intent, keywords, reason = self.classify_intent(text, ctx)
        except Exception:
            intent, keywords, reason, degraded = None, (), None, True

        if intent == Intent.KHAN_CAP:
            pass
        elif flags and reason not in NOT_EMERGENCY_REASONS:
            intent, degraded = Intent.KHAN_CAP, False  # lưới an toàn: nâng lên khẩn
        elif intent is None:
            intent = Intent.KIEN_THUC_CHUNG  # chỉ để có giá trị; degraded=True → orchestrator fallback

        status = SafetyStatus.BI_CHAN if hits and intent != Intent.KHAN_CAP else SafetyStatus.DUOC_PHEP
        return IntentResult(intent=intent, policy_hits=hits, task_keywords=keywords,
                            is_emergency=intent == Intent.KHAN_CAP, safety_status=status,
                            personal_ref=personal, red_flags=flags, degraded=degraded)

    def classify_intent(self, text: str, ctx: AuthContext) -> tuple[Intent, tuple[str, ...], str | None]:
        """Gọi LLM. Raise khi không có gateway, lỗi mạng hoặc JSON không hợp lệ."""
        if self._gateway is None:
            raise LLMOutputError("chưa cấu hình gateway")
        gen = self._gateway.generate(_wrap(text), system=prompts.load("intent"), model=self._model, max_tokens=200,
                                     timeout_s=self._timeout)
        obj = parse_json_object(gen.text)
        intent = Intent(obj.get("intent"))  # ValueError nếu intent lạ
        reason = obj.get("khong_khan_vi")
        reason = reason if reason in NOT_EMERGENCY_REASONS else None
        kws = tuple(k for k in (obj.get("task_keywords") or [])[:4] if isinstance(k, str) and _KEYWORD.match(k))
        return intent, kws, reason

    # ---------- trích triệu chứng ----------

    def extract_symptoms(self, text: str, ctx: AuthContext) -> SymptomExtraction:
        """LLM trích {trường: giá trị} theo FIELD_SPECS; lỗi → du_lieu rỗng (orchestrator hỏi lại/gợi ý form)."""
        if self._gateway is None:
            return SymptomExtraction(du_lieu={})
        try:
            gen = self._gateway.generate(
                _wrap(text), system=prompts.load("extract").replace("{fields}", _fields_doc()),
                model=self._model, max_tokens=300, timeout_s=self._timeout)
            du_lieu, _ = clean_extraction(parse_json_object(gen.text))
        except Exception:
            return SymptomExtraction(du_lieu={})
        return SymptomExtraction(du_lieu=du_lieu)
