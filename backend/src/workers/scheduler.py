"""Đăng ký cron cho W01-W04 (APScheduler). Mỗi job mở một giao dịch và chỉ gọi hàm `run` của worker."""
from __future__ import annotations

from collections.abc import Callable

from src.core.db import UnitOfWork
from src.workers import cache_cleanup, non_response, reminder, screening_backfill

JOBS: dict[str, tuple[Callable, dict]] = {
    "W01_reminder": (reminder.run, {"minute": "*/5"}),
    "W02_non_response": (non_response.run, {"hour": 8, "minute": 0}),
    "W03_screening_backfill": (screening_backfill.run, {"minute": "*/10"}),
    "W04_cache_cleanup": (cache_cleanup.run, {"hour": 3, "minute": 0}),
}


def _wrap(fn: Callable) -> Callable[[], None]:
    def job() -> None:
        with UnitOfWork() as uow:
            fn(uow.session)
    return job


def build_scheduler():
    """TODO: cần `apscheduler` (chưa trong môi trường); import lười để module vẫn import được."""
    from apscheduler.schedulers.background import BackgroundScheduler

    sched = BackgroundScheduler(timezone="Asia/Ho_Chi_Minh")
    for name, (fn, cron) in JOBS.items():
        sched.add_job(_wrap(fn), "cron", id=name, **cron)
    return sched
