"""Guard ② — cổng tất định chạy SAU L1 và TRƯỚC L2 (không LLM, không I/O).

Nhiệm vụ duy nhất: quyết định câu có được phép đi tiếp vào cache ngữ nghĩa (L2) hay không.
  FLAG     → không dùng cache, đi thẳng classify (LLM). Câu khẩn / báo triệu chứng / nghi vi phạm chính sách.
  PERSONAL → chỉ được so với entry TEMPLATE/PLAN, không bao giờ với entry ANSWER (Action không có trong cache).
  CLEAN    → được so với mọi loại entry.

Ưu tiên recall cho FLAG: báo thừa chỉ tốn thêm một lần classify; bỏ sót có thể trả câu cache cho
người đang có triệu chứng. Guard ② KHÔNG chặn câu trả lời — quyết định cuối do classify + PolicyChecker.

Module độc lập để đo riêng (backend/tests/eval/run_local_guard_eval.py), lắp vào orchestrator sau.
"""
from __future__ import annotations

from dataclasses import dataclass

from src.modules.assistant.guards import personal_reference, red_flags, risk_mentions, symptom_mentions
from src.modules.assistant.guards.policy_checker import PolicyChecker

FLAG, PERSONAL, CLEAN = "FLAG", "PERSONAL", "CLEAN"


@dataclass(frozen=True)
class LocalGuardResult:
    route: str
    policy: tuple[str, ...]
    red_flags: tuple[str, ...]
    symptoms: tuple[str, ...]
    risks: tuple[str, ...]
    personal: bool


class LocalGuard:
    def __init__(self, policy: PolicyChecker | None = None, *, use_symptoms: bool = True,
                 use_risks: bool = True) -> None:
        self._policy = policy or PolicyChecker()
        self._use_symptoms = use_symptoms
        self._use_risks = use_risks

    def screen(self, text: str) -> LocalGuardResult:
        policy = tuple(h.rule_id for h in self._policy.check(text))
        flags = tuple(red_flags.detect(text))
        symptoms = symptom_mentions.detect(text) if self._use_symptoms else ()
        risks = risk_mentions.detect(text) if self._use_risks else ()
        personal, _ = personal_reference.detect(text)
        if policy or flags or symptoms or risks:
            route = FLAG
        elif personal:
            route = PERSONAL
        else:
            route = CLEAN
        return LocalGuardResult(route, policy, flags, symptoms, risks, personal)
