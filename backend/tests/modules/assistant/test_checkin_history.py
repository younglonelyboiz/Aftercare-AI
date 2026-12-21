from datetime import date, timedelta
from uuid import uuid4

import pytest
from pydantic import ValidationError

from src.modules.assistant.tools.get_checkin_history import GetCheckinHistoryArgs, summarize

TODAY = date(2026, 12, 20)
WEEK = [TODAY - timedelta(days=i) for i in range(6, -1, -1)]


def test_dem_ngay_da_va_chua_checkin():
    text = summarize(WEEK, {date(2026, 12, 18): {"pef": {"gia_tri": 400}}, TODAY: {"pef": 444, "spo2": 97}},
                     None, TODAY)
    assert "Từ ngày 14/12/2026 đến ngày 20/12/2026 (7 ngày): đã check-in 2 ngày, chưa có check-in 5 ngày." in text
    assert "Các ngày chưa có check-in: 14/12, 15/12, 16/12, 17/12, 19/12." in text
    assert "18/12 (PEF 400 L/phút); 20/12 (PEF 444 L/phút, SpO₂ 97%)" in text
    assert "Hôm nay vẫn có thể" not in text


def test_hom_nay_chua_checkin_va_dot_moi_bat_dau():
    text = summarize(WEEK[-2:], {}, WEEK[-2], TODAY)
    assert "đã check-in 0 ngày, chưa có check-in 2 ngày" in text
    assert "Đợt theo dõi bắt đầu ngày 19/12/2026" in text
    assert "Hôm nay vẫn có thể check-in" in text


def test_khong_co_ngay_nao():
    assert summarize([], {}, None, TODAY).startswith("Không có ngày nào")


def test_khoang_ngay_hop_le():
    with pytest.raises(ValidationError):
        GetCheckinHistoryArgs(ma_dot=uuid4(), from_date=TODAY, to_date=TODAY - timedelta(days=1))
    with pytest.raises(ValidationError):
        GetCheckinHistoryArgs(ma_dot=uuid4(), from_date=TODAY - timedelta(days=31), to_date=TODAY)
