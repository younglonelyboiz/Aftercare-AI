"""Đặt lại dữ liệu demo từ dòng lệnh (cùng logic với nút trong trang quản trị).

Chạy: cd backend && ../venv/bin/python -m scripts.demo_reset
XOÁ toàn bộ check-in, hồ sơ, tin nhắn, thông báo... của DB đang cấu hình, rồi tạo lại lịch sử demo.
"""
from __future__ import annotations

import json

import src.main  # noqa: F401  (nạp đủ model SQLAlchemy như khi chạy server)
from src.core.db import UnitOfWork
from src.workers import demo_clock, demo_data


def main() -> None:
    demo_clock.reset_offset()
    with UnitOfWork() as uow:
        out = demo_data.reset(uow.session, demo_clock.now())
    print(json.dumps(out, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
