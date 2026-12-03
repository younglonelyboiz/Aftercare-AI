"""A12 — Input Guard and Intent.

Hai kết quả độc lập: `intent` (5 loại) và `policy_hits` (từ PolicyChecker).
Đánh giá offline: tests/eval/intent_policy_cases.jsonl, tests/eval/extraction_cases.jsonl.

KHUNG: classify_intent và extract_symptoms chưa gọi LLM.
TODO: prompt prompts/intent.md qua ModelGateway; luật phủ định/giả định;
trích task_keywords cho A17; extract_symptoms theo fields của asthma_v1.yaml.
"""
from __future__ import annotations

from typing import Protocol

from src.core.security import AuthContext
from src.modules.assistant.guards import personal_reference
from src.modules.assistant.schemas import Intent, IntentResult, PolicyHit, SafetyStatus, SymptomExtraction


class PolicyCheckerProto(Protocol):
    def check(self, text: str) -> tuple[PolicyHit, ...]: ...


class InputGuard:
    def __init__(self, policy_checker: PolicyCheckerProto, gateway=None) -> None:
        self._policy = policy_checker
        self._gateway = gateway

    def classify(self, text: str, ctx: AuthContext) -> IntentResult:
        hits = self._policy.check(text)
        intent, keywords = self.classify_intent(text, ctx)
        if hits and intent != Intent.KHAN_CAP:
            status = SafetyStatus.BI_CHAN
        else:
            status = SafetyStatus.DUOC_PHEP
        personal, _ = personal_reference.detect(text)
        return IntentResult(intent=intent, policy_hits=hits, task_keywords=keywords,
                            is_emergency=intent == Intent.KHAN_CAP, safety_status=status, personal_ref=personal)

    def classify_intent(self, text: str, ctx: AuthContext) -> tuple[Intent, tuple[str, ...]]:
        return Intent.KIEN_THUC_CHUNG, ()  # TODO(A12): LLM + luật khẩn cấp tất định

    def extract_symptoms(self, text: str, ctx: AuthContext) -> SymptomExtraction:
        return SymptomExtraction(du_lieu={})  # TODO(A12): trích theo asthma_v1.yaml fields
