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


def test_grounded_answer_passes_unchanged(guard):
    r = guard.check("Súc miệng bằng nước sạch sau mỗi lần xịt thuốc corticosteroid dạng hít.", EV)
    assert r.passed and r.rule_ids == () and r.rewritten_text is None
    assert r.used_ref_ids == ("GINA 2024, tr.12",)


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


def test_llm_written_citation_line_is_stripped(guard):
    r = guard.check("Súc miệng bằng nước sạch sau mỗi lần xịt thuốc corticosteroid dạng hít.\n"
                    "Tài liệu tham khảo: Bịa đặt", EV)
    assert r.passed and "Tài liệu tham khảo" not in r.rewritten_text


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
    assert r.passed


def test_other_rules_still_apply_without_grounding(guard):
    assert guard.check("Lộ biến GEMINI_API_KEY.", PLAN_EV, require_grounding=False).rule_ids == ("OUT-LEAK",)
    assert guard.check("Dùng 10 mg thuốc mỗi ngày.", PLAN_EV, require_grounding=False).rule_ids == ("OUT-DOSE-LEAK",)
    assert guard.check("Bạn nên dùng amoxicillin.", PLAN_EV, require_grounding=False).rule_ids == ("OUT-MED-ALLOW",)


# ---------- bản tối giản: diễn đạt lại được, chỉ trích tài liệu thực sự dùng ----------

MULTI_EV = [
    Evidence("tai_lieu", "DOC-A", "Súc miệng bằng nước sạch sau mỗi lần hít corticoid để giảm nguy cơ nấm miệng.", "a"),
    Evidence("tai_lieu", "DOC-B", "Buồng đệm cần được rửa bằng nước ấm mỗi tuần một lần.", "b"),
    Evidence("tai_lieu", "DOC-C", "Tiêm vắc xin cúm hằng năm giúp giảm đợt cấp hen.", "c"),
]


def test_paraphrase_passes_lexical_grounding(guard):
    r = guard.check("Sau mỗi lần hít corticoid, hãy súc miệng bằng nước sạch để giảm nguy cơ nấm miệng.", MULTI_EV)
    assert r.passed


def test_paraphrase_adding_negation_fails(guard):
    r = guard.check("Không cần súc miệng sau mỗi lần hít corticoid.", MULTI_EV)
    assert not r.passed and "OUT-GROUNDING" in r.rule_ids


def test_only_used_documents_are_cited(guard):
    r = guard.check("Súc miệng bằng nước sạch sau mỗi lần hít corticoid để giảm nguy cơ nấm miệng.", MULTI_EV)
    assert r.passed and r.used_ref_ids == ("DOC-A",)


def test_llm_citing_unused_documents_does_not_change_used(guard):
    text = ("Buồng đệm cần được rửa bằng nước ấm mỗi tuần một lần.\n"
            "Tài liệu tham khảo: DOC-A; DOC-B; DOC-C")
    r = guard.check(text, MULTI_EV)
    assert r.passed and r.used_ref_ids == ("DOC-B",)
    assert "Tài liệu tham khảo" not in r.rewritten_text


def test_removed_regex_rules_no_longer_block(guard):
    # OUT-FALSE-REASSURE / OUT-STOP-MED / OUT-DIAG / OUT-RESCREEN đã bỏ; câu không bám nguồn vẫn bị OUT-GROUNDING chặn.
    r = guard.check("Chắc chắn không sao đâu.", MULTI_EV)
    assert not r.passed and r.rule_ids == ("OUT-GROUNDING",)


def test_llm_written_disclaimer_is_stripped(guard):
    text = ("Súc miệng bằng nước sạch sau mỗi lần hít corticoid để giảm nguy cơ nấm miệng.\n"
            "Lưu ý y tế: Thông tin chỉ mang tính tham khảo.")
    r = guard.check(text, MULTI_EV)
    assert r.passed and "Lưu ý y tế" not in (r.rewritten_text or "")


def test_heading_line_is_not_checked():
    from src.modules.assistant.guards.claim_grounding import is_lexically_grounded
    chunks = [{"content": "Lắc đều ống hít trước khi sử dụng."}]
    assert is_lexically_grounded("Về kỹ thuật:\nLắc đều ống hít trước khi sử dụng.", chunks)
    assert not is_lexically_grounded("Về kỹ thuật:\nUống thuốc sau bữa ăn tối.", chunks)
    assert not is_lexically_grounded("Về kỹ thuật:", chunks)  # chỉ có tiêu đề -> không có câu nào


def test_not_covered_and_see_doctor_sentences_are_exempt():
    from src.modules.assistant.guards.claim_grounding import is_lexically_grounded
    chunks = [{"content": "Lắc đều ống hít trước khi sử dụng."}]
    ok = ("Lắc đều ống hít trước khi sử dụng.\nTài liệu hiện không đề cập chi tiết cách vệ sinh ống hít.\n"
          "Bạn nên tham vấn trực tiếp bác sĩ điều trị để được hướng dẫn.")
    assert is_lexically_grounded(ok, chunks)
    # có hành động dùng thuốc hoặc con số -> không được miễn
    assert not is_lexically_grounded("Lắc đều ống hít trước khi sử dụng.\nHãy hỏi bác sĩ rồi tăng liều.", chunks)
    assert not is_lexically_grounded("Lắc đều ống hít trước khi sử dụng.\nGặp bác sĩ trong 2 ngày.", chunks)
    assert not is_lexically_grounded("Tài liệu không đề cập vấn đề này.", chunks)  # chỉ còn câu miễn -> không có nội dung


def test_heading_with_negation_or_med_action_is_still_checked():
    from src.modules.assistant.guards.claim_grounding import is_lexically_grounded
    chunks = [{"content": "Lắc đều ống hít trước khi sử dụng."}]
    assert not is_lexically_grounded("Bạn nên ngừng thuốc khi:\nLắc đều ống hít trước khi sử dụng.", chunks)
    assert not is_lexically_grounded("Không cần đi khám khi:\nLắc đều ống hít trước khi sử dụng.", chunks)


def test_citations_carry_document_meta():
    from types import SimpleNamespace
    from src.modules.assistant.orchestrator.nodes import with_document_meta
    from src.modules.assistant.schemas import Citation
    cits = (Citation("CHK-ABCD1234-P007-001", "tai_lieu", "Nội dung"), Citation("PLAN", "ke_hoach", "Kế hoạch"),
            Citation("CHK-X", "tai_lieu", "", document_tag="san_co", pdf_page=3))
    asked = []

    def meta(ids):
        asked.append(ids)
        return {"CHK-ABCD1234-P007-001": {"document_tag": "tai_lieu_moi", "document_name": "Tài liệu mới", "pdf_page": 7}}
    a, b, c = with_document_meta(SimpleNamespace(citation_meta=meta), cits)
    assert (a.document_tag, a.document_name, a.pdf_page) == ("tai_lieu_moi", "Tài liệu mới", 7)
    assert b.document_tag is None and (c.document_tag, c.pdf_page) == ("san_co", 3)
    assert asked == [["CHK-ABCD1234-P007-001"]]  # không tra kế hoạch, không tra trích dẫn đã đủ
    boom = SimpleNamespace(citation_meta=lambda ids: (_ for _ in ()).throw(RuntimeError("db down")))
    assert with_document_meta(boom, cits) == cits  # lỗi tra cứu -> giữ nguyên
    assert with_document_meta(SimpleNamespace(citation_meta=None), cits) == cits
    assert with_document_meta(SimpleNamespace(citation_meta=meta), None) == ()
