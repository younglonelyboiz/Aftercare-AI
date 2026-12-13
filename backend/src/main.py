"""FastAPI app: gắn router các module, chạy scheduler W01-W04 trong lifespan."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.core.config import get_settings
from src.core.errors import register_exception_handlers
from src.core.security import set_ctx_resolver
from src.modules.care.router import router as care_router
from src.modules.cases.router import router as cases_router
from src.modules.identity import service as identity_service
from src.modules.identity.router import router as identity_router
from src.modules.knowledge.router import router as knowledge_router
from src.modules.knowledge.router import viewer_router as knowledge_viewer_router
from src.modules.notifications.router import router as notifications_router
from src.modules.observation.router import router as observation_router
from src.modules.screening.router import router as screening_router


log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI):
    sched = None
    if get_settings().SCHEDULER_ENABLED:
        try:
            from src.workers.scheduler import build_scheduler
            sched = build_scheduler()
            sched.start()
        except Exception as exc:  # thiếu apscheduler / lỗi cấu hình: API vẫn chạy
            log.warning("Không khởi động được scheduler: %s", exc)
    yield
    if sched is not None:
        sched.shutdown(wait=False)


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.PROJECT_NAME, lifespan=lifespan)
    register_exception_handlers(app)
    app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True,
                       allow_methods=["*"], allow_headers=["*"])
    set_ctx_resolver(identity_service.resolve_ctx)  # get_ctx tra DB: tài khoản còn hoạt động, đợt đang mở
    prefix = settings.API_V1_STR
    for r in (identity_router, care_router, observation_router, screening_router, cases_router, notifications_router,
              knowledge_router, knowledge_viewer_router):
        app.include_router(r, prefix=prefix)
    if settings.DEMO_MODE:
        from src.workers.demo_clock import router as demo_router
        app.include_router(demo_router, prefix=prefix)
    try:
        from src.modules.assistant.router import router as assistant_router
        app.include_router(assistant_router, prefix=prefix)
    except ImportError:
        pass  # assistant chưa có router

    @app.get("/health")
    def health() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
