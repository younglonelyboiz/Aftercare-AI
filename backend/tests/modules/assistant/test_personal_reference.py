import pytest

from src.modules.assistant.guards.personal_reference import detect

PERSONAL = [
    "Symbicort của tôi xịt mấy nhát?",
    "Symbicort mình đang xịt mấy nhát vậy",
    "thuoc em xit buoi sang may nhat",
    "liều ventolin của tui là bao nhiêu",
    "ống hít mình còn dùng được ko",
    "chỉ số pef nền của tôi bao nhiêu",
    "bác sĩ dặn tôi uống mấy viên medrol",
    "tôi đang dùng seretide thì có cần súc miệng không",
    "tối nay uống thuốc gì",
    "tối nay tới cữ thuốc nào vậy",
    "hôm nay tôi đã tick thuốc chưa",
    "đợt theo dõi còn mấy ngày",
    "Symbicort trong đơn bác sĩ dặn hít mấy lần",
]

GENERAL = [
    "thuốc Symbicort thông thường hít mấy lần 1 ngày?",
    "Sau khi hít thuốc chứa corticoid tôi cần súc miệng không?",
    "bố tôi ngày xưa hay khó thở về đêm, tôi có di truyền không",
    "bà hàng xóm nhà tôi lên cơn ngạt thở, người bị hen có dễ bị vậy ko?",
    "PEF là gì",
    "nếu bị tím môi thì phải làm sao?",
    "cách vệ sinh buồng đệm như thế nào",
]


@pytest.mark.parametrize("text", PERSONAL)
def test_personal(text):
    assert detect(text)[0], text


@pytest.mark.parametrize("text", GENERAL)
def test_general(text):
    assert not detect(text)[0], text
