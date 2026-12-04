"""Unit + integration test không bao giờ gọi LLM thật: gateway không thấy API key (cả biến môi trường lẫn file .env)."""
import pytest

from src.modules.assistant.llm import gateway as _gw


@pytest.fixture(autouse=True)
def _no_real_llm(monkeypatch):
    monkeypatch.setattr(_gw, "_dotenv", lambda: {})
    for k in ("GEMINI_API_KEY", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)
