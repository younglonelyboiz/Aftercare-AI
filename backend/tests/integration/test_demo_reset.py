"""Đặt lại dữ liệu demo trên DB test: đúng kịch bản và chạy lại nhiều lần vẫn cùng kết quả."""
from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import text

from src.workers import demo_data

pytestmark = pytest.mark.integration
NOW = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh"))  # bộ sàng lọc tính "vàng >= 24 giờ" theo giờ thật


def _cases(session):
    return session.execute(text(
        "SELECT p.ho_ten, c.loai_viec, c.uu_tien, c.trang_thai FROM care_cases c "
        "JOIN care_episodes e ON e.ma = c.ma_dot JOIN patients p ON p.ma = e.ma_benh_nhan ORDER BY c.tao_luc")).all()


def test_reset_builds_scenario_and_is_repeatable(session):
    session.execute(text("INSERT INTO users (ma, ten_dang_nhap, ten_hien_thi, vai_tro, mat_khau_bam, quyen_bo_sung, "
                         "dang_hoat_dong, tao_luc) VALUES (gen_random_uuid(), 'bn_tam', 'Tạm', 'benh_nhan', 'x', '{}', "
                         "true, now())"))
    out = demo_data.reset(session, NOW)
    h = out["history"]
    assert h["mai"] == ["XANH"] * 9 and h["long"] == ["XANH"] * 8
    assert h["an"][-2:] == ["VANG", "DO"] and set(h["an"][:-2]) == {"XANH"}
    assert h["hoa"][-1] == "DO" and h["nam"] == ["XANH"] * 6
    assert _cases(session) == [
        ("Nguyễn Văn An", "canh_bao", "CAO", "HOAN_TAT"),
        ("Nguyễn Văn An", "canh_bao", "KHAN", "CHO_NHAN"),
        ("Đỗ Thị Hoa", "canh_bao", "KHAN", "CHO_NHAN"),
        ("Vũ Đức Nam", "yeu_cau_lien_he", "THUONG", "CHO_NHAN"),
    ]
    assert session.execute(text("SELECT count(*) FROM users WHERE ten_dang_nhap = 'bn_tam'")).scalar() == 0
    # hôm nay Mai/Long chưa check-in; Long thiếu đúng ngày cách đây 3 ngày
    days = lambda dot: [r[0].isoformat() for r in session.execute(  # noqa: E731
        text("SELECT ngay_lich FROM observations WHERE ma_dot = :d ORDER BY 1"), {"d": dot})]
    assert NOW.date().isoformat() not in days(demo_data.PATIENTS["mai"][2])
    assert (NOW.date() - timedelta(days=3)).isoformat() not in days(demo_data.PATIENTS["long"][2])

    again = demo_data.reset(session, NOW)
    assert again["counts"] == out["counts"] and again["history"] == out["history"]
