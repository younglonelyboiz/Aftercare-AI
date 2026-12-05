"""Đồng hồ demo: cửa sổ chạy W01 khi nhảy giờ phải phủ tới đúng mốc đích."""
from datetime import datetime, timedelta

from src.workers import demo_clock, reminder


def test_run_between_window_reaches_target_slot(monkeypatch):
    calls = []
    monkeypatch.setattr(reminder, "run", lambda db, now, horizon_minutes: calls.append((now, horizon_minutes)) or 0)
    start = datetime(2026, 12, 5, 7, 58, 37, tzinfo=demo_clock.TZ)  # giờ giả hiện tại có giây lẻ
    target = datetime(2026, 12, 5, 8, 0, tzinfo=demo_clock.TZ)      # mốc uống thuốc 08:00
    demo_clock._run_between(None, start, target)
    now, horizon = calls[0]
    assert now + timedelta(minutes=horizon) >= target
