"""Câu nguồn cho LLM phải ghi giờ Việt Nam, không để lộ giờ UTC lấy từ DB."""
from datetime import date, datetime, timezone

from src.modules.assistant.orchestrator.nodes import _data_text
from src.modules.assistant.schemas import ToolResult


def test_lich_tai_kham_doi_sang_gio_viet_nam():
    text = _data_text(ToolResult("get_episode_info", ok=True, data={
        "bat_dau_luc": datetime(2026, 9, 30, 18, 0, tzinfo=timezone.utc),  # 01:00 hôm sau ở Việt Nam
        "tai_kham_luc": datetime(2026, 12, 26, 2, 0, tzinfo=timezone.utc),
        "ket_thuc_du_kien": date(2026, 12, 31), "noi_tai_kham": "Phòng khám Hô hấp, tầng 2"}))
    assert text.splitlines() == [
        "Bắt đầu theo dõi: 01:00 ngày 01/10/2026.", "Lịch tái khám: 09:00 ngày 26/12/2026.",
        "Nơi tái khám: Phòng khám Hô hấp, tầng 2.", "Dự kiến kết thúc theo dõi: 31/12/2026."]


def test_gio_dung_thuoc_doi_sang_gio_viet_nam():
    for at in (datetime(2026, 12, 25, 1, 5, tzinfo=timezone.utc), "2026-12-25T01:05:00+00:00"):
        text = _data_text(ToolResult("get_medication_logs", ok=True, data=[
            {"med_key": "symbicort", "ngay_du_kien": "2026-12-25", "gio_du_kien": "08:00", "dung_thuc_te_luc": at}]))
        assert "đã ghi nhận dùng lúc 08:05 ngày 25/12/2026." in text
