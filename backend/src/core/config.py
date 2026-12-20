"""Cấu hình ứng dụng (pydantic-settings) và feature flags."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(_ROOT / ".env"), env_file_encoding="utf-8", extra="ignore"
    )

    PROJECT_NAME: str = "Aftercare-AI"
    API_V1_STR: str = "/api/v1"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Database
    DATABASE_URL: str | None = None
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = 5432
    POSTGRES_DB: str = "aftercare_ai"  # DB của backend/app cũ, backend mới KHÔNG dùng
    # Backend mới dùng DB riêng để không đụng schema cũ (trùng tên bảng users, patients, ...).
    REBUILD_POSTGRES_DB: str = "aftercare_rebuild"
    POSTGRES_USER: str = "postgres"
    POSTGRES_PASSWORD: str = "postgres"
    PGVECTOR_TABLE_NAME: str = "medical_knowledge_chunks"

    # Redis
    REDIS_URL: str | None = None

    # Auth
    JWT_SECRET: str = "change-me"
    JWT_ALGORITHM: str = "HS256"
    SESSION_HOURS: int = 8
    COOKIE_SECURE: bool = False
    SCHEDULER_ENABLED: bool = True  # chạy W01-W04 trong tiến trình API (tắt khi chạy nhiều worker uvicorn)
    DEMO_MODE: bool = True  # bật /auth/demo-accounts và /auth/demo-login (tắt khi triển khai thật)

    # LLM
    OPENROUTER_API_KEY: str = ""
    OPENROUTER_MODEL: str = "openai/gpt-4o"
    OPENROUTER_BASE_URL: str = "https://openrouter.ai/api/v1"
    OPENROUTER_MAX_TOKENS: int = 1500
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-2.5-flash"
    LLM_TIMEOUT_SECONDS: float = 20.0
    EVIDENCE_MIN_SCORE: float = 0.35

    # Embedding / reranker
    EMBEDDING_MODEL: str = "BAAI/bge-m3"
    EMBEDDING_DIM: int = 1024
    EMBEDDING_DEVICE: str = "cuda"
    RERANKER_MODEL: str = "BAAI/bge-reranker-v2-m3"
    RERANKER_DEVICE: str = "cuda"

    # Feature flags (ADR-001, ADR-002)
    CACHE_ENABLED: bool = False
    PLAN_CACHE_ENABLED: bool = False  # chưa dùng ở v1: Plan Cache (ADR-002) là hướng phát triển
    # Câu cá nhân L2 MISS: "loop" = agent loop (quan sát kết quả tool rồi quyết định), "single" = planner một lượt.
    AGENT_MODE: str = "loop"
    CACHE_L2_THRESHOLD: float = Field(default=0.82, ge=0.0, le=1.0)  # B1 tuned, benchmarks/cache/.../dev/lock.json

    @property
    def database_url(self) -> str:
        if self.DATABASE_URL:
            return self.DATABASE_URL
        return (
            f"postgresql+psycopg2://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}"
            f"@{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.REBUILD_POSTGRES_DB}"
        )

    @property
    def cors_origins(self) -> list[str]:
        return [v.strip() for v in self.CORS_ORIGINS.split(",") if v.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache(maxsize=1)
def _dotenv_values() -> dict[str, str]:
    from dotenv import dotenv_values

    path = Settings.model_config.get("env_file")
    return {k: v for k, v in dotenv_values(path).items() if v} if path else {}


def env_value(name: str, default: str = "") -> str:
    """Biến môi trường; không có thì đọc file .env của dự án.

    pydantic-settings đọc .env vào Settings nhưng không export ra os.environ, nên công tắc đọc trực tiếp
    (IR_D2Q, RERANK_CANDIDATES, ...) sẽ bị bỏ qua khi chạy uvicorn trên máy nếu chỉ dùng os.getenv.
    """
    return os.environ.get(name) or _dotenv_values().get(name) or default
