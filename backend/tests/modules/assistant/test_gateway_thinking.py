"""Gateway: model có suy nghĩ (Gemini 3.x) được chừa thêm token và đặt mức suy nghĩ; model thường giữ nguyên."""
from src.modules.assistant.llm.gateway import THINKING_TOKEN_HEADROOM, LLMGateway


def _client(monkeypatch, model, effort=None):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    if effort:
        monkeypatch.setenv("LLM_REASONING_EFFORT", effort)
    return LLMGateway()._openrouter(model, max_tokens=1024, timeout_s=20)


def test_thinking_model_gets_headroom_and_minimal_reasoning(monkeypatch):
    monkeypatch.delenv("LLM_REASONING_EFFORT", raising=False)
    c = _client(monkeypatch, "google/gemini-3.7-flash")
    assert c.max_tokens == 1024 + THINKING_TOKEN_HEADROOM
    assert c.extra_body == {"reasoning": {"effort": "minimal"}}
    assert c.temperature == 0.0


def test_reasoning_effort_configurable(monkeypatch):
    assert _client(monkeypatch, "google/gemini-3.7-flash", "low").extra_body["reasoning"]["effort"] == "low"


def test_regular_model_unchanged(monkeypatch):
    c = _client(monkeypatch, "openai/gpt-4o")
    assert c.max_tokens == 1024 and not c.extra_body
