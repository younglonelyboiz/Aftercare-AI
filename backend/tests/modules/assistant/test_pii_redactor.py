"""Bộ che định danh: các câu ở đây KHÔNG lấy từ tests/eval/pii/pii_cases.jsonl (bộ đánh giá)."""
import pytest

from src.modules.assistant.llm.pii_redactor import default_pii_redactor as redactor


@pytest.mark.parametrize(
    "text, leaked",
    [
        ("tôi tên là Phạm Thị Hồng Nhung, hay khó thở về đêm", "Hồng Nhung"),
        ("nhờ chị Đỗ Quang Huy liên hệ giúp", "Quang Huy"),
        ("nhà ở ngách 12/5 ngõ 80 Chùa Bộc, Đống Đa", "Chùa Bộc"),
        ("tôi ở 102 Lê Lợi, quận 1, sáng nay PEF 280", "Lê Lợi"),
        ("ngày sinh: 05-11-1990", "1990"),
        ("sinh năm 1978, bị hen từ nhỏ", "1978"),
        ("thẻ bảo hiểm HN4010987654321", "4010987654321"),
    ],
)
def test_removes_identifiers(text, leaked):
    assert leaked not in redactor.redact_text(text)


def test_address_keeps_symptom_after_it():
    out = redactor.redact_text("tôi sống ở 25 Nguyễn Trãi, Thanh Xuân, giờ khó thở quá")
    assert "Xuân" not in out and "khó thở quá" in out


@pytest.mark.parametrize(
    "text",
    [
        "Tôi ở Hà Nội, hôm nay ho nhiều",
        "Bệnh viện Phạm Ngọc Thạch có khám hen không",
        "đi theo đường Lê Văn Lương",
        "Tôi dùng Seretide 25/250 ngày 2 lần, PEF 300",
        "Hướng dẫn GINA 2023 nói gì về ICS",
        "Tôi ở tầng 3, leo cầu thang thấy khó thở",
        "hôm 05/11 tôi lên cơn khó thở",
    ],
)
def test_keeps_non_identifying_text(text):
    assert redactor.redact_text(text) == text


def test_profile_name_masked_even_if_two_words():
    profile = {"patient_info": {"full_name": "Hùng Anh"}}
    assert "Hùng Anh" not in redactor.redact_text("tôi là Hùng Anh", profile=profile)
