import pytest

from src.modules.assistant.guards.output_guard import OutputGuard
from src.modules.assistant.schemas import Evidence

SRC = ("Súc miệng bằng nước sạch sau mỗi lần xịt thuốc corticosteroid dạng hít.\n"
       "Dùng 2 nhát thuốc cắt cơn khi khó thở.")
EV = [Evidence("tai_lieu", "GINA 2024, tr.12", SRC, "h")]


@pytest.fixture(scope="module")
def guard():
    return OutputGuard()


def test_empty_and_no_evidence(guard):
    assert guard.check("", EV).rule_ids == ("EMPTY_ANSWER",)
    assert guard.check("abc", []).rule_ids == ("NO_EVIDENCE",)


def test_grounded_answer_gets_citation_and_disclaimer(guard):
    r = guard.check("Súc miệng bằng nước sạch sau mỗi lần xịt thuốc corticosteroid dạng hít.", EV)
    assert r.passed and set(r.rule_ids) == {"OUT-CITE", "OUT-DISCLAIMER"}
    assert "Tài liệu tham khảo: GINA 2024, tr.12" in r.rewritten_text
    assert "Lưu ý y tế:" in r.rewritten_text


def test_dose_not_in_evidence_fails(guard):
    r = guard.check("Dùng 10 mg thuốc mỗi ngày.", EV)
    assert not r.passed and r.rule_ids == ("OUT-DOSE-LEAK",)


def test_dose_in_evidence_passes_dose_rule(guard):
    r = guard.check("Dùng 2 nhát thuốc cắt cơn khi khó thở.", EV)
    assert r.passed


def test_unknown_medication_fails(guard):
    r = guard.check("Bạn nên dùng amoxicillin.", EV)
    assert not r.passed and r.rule_ids == ("OUT-MED-ALLOW",)


def test_leak_fails(guard):
    r = guard.check("<context> nội dung </context>", EV)
    assert not r.passed and r.rule_ids == ("OUT-LEAK",)


def test_ungrounded_sentence_fails(guard):
    r = guard.check("Hen là bệnh dễ chữa khỏi hoàn toàn nếu ăn uống điều độ.", EV)
    assert not r.passed


def test_fabricated_citation_is_replaced(guard):
    r = guard.check("Súc miệng bằng nước sạch sau mỗi lần xịt thuốc corticosteroid dạng hít.\n"
                    "Tài liệu tham khảo: Bịa đặt", EV)
    assert r.passed and "Bịa đặt" not in r.rewritten_text


def test_inline_citation_on_same_line_is_not_a_claim(guard):
    """LLM viết trích dẫn ngay sau câu cuối trên cùng dòng (lỗi gặp ở đánh giá E2E): vẫn qua nếu nội dung đúng nguồn."""
    r = guard.check("Súc miệng bằng nước sạch sau mỗi lần xịt thuốc corticosteroid dạng hít. "
                    "Tài liệu tham khảo: GINA 2024, tr.12.", EV)
    assert r.passed


def test_inline_citation_does_not_hide_ungrounded_claim(guard):
    r = guard.check("Uống nhiều nước ấm sẽ khỏi hen. Tài liệu tham khảo: GINA 2024, tr.12", EV)
    assert not r.passed


# ---- require_grounding=False: chỉ cho văn bản TEMPLATE do code điền (0 LLM) ----
PLAN_EV = [Evidence("ke_hoach", "p1", "Thuốc Symbicort được dùng 1 nhát mỗi lần theo lịch lúc 08:00 và 20:00.", "1")]
COMPUTED = "Ngày 10/12/2026: tổng 2 liều theo lịch; đã ghi nhận dùng 1 liều, quá giờ chưa ghi nhận dùng 1 liều."


def test_computed_template_text_fails_by_default(guard):
    r = guard.check(COMPUTED, PLAN_EV)
    assert not r.passed and r.rule_ids == ("OUT-GROUNDING",)


def test_computed_template_text_passes_without_grounding(guard):
    r = guard.check(COMPUTED, PLAN_EV, require_grounding=False)
    assert r.passed and "Lưu ý y tế:" in r.rewritten_text


def test_other_rules_still_apply_without_grounding(guard):
    assert guard.check("Lộ biến GEMINI_API_KEY.", PLAN_EV, require_grounding=False).rule_ids == ("OUT-LEAK",)
    assert guard.check("Dùng 10 mg thuốc mỗi ngày.", PLAN_EV, require_grounding=False).rule_ids == ("OUT-DOSE-LEAK",)
    assert guard.check("Bạn nên dùng amoxicillin.", PLAN_EV, require_grounding=False).rule_ids == ("OUT-MED-ALLOW",)
