"""A14 — Model Gateway: điểm duy nhất gọi nhà cung cấp AI.

Gọi model qua LangChain: OpenRouter (ưu tiên, `ChatOpenAI` vì OpenRouter tương thích API OpenAI)
-> Gemini (dự phòng, `ChatGoogleGenerativeAI`). Giảm định danh (PII) trước khi gửi ra ngoài.
Khóa API đọc lười từ biến môi trường. Hết thời gian chờ -> GatewayTimeout.
"""
from __future__ import annotations

import logging
import os
from functools import lru_cache
import time
from typing import Any, Protocol

from src.modules.assistant.llm.pii_redactor import default_pii_redactor
from langchain_core.language_models import BaseChatModel

from src.modules.assistant.llm.tracer import Tracer, default_tracer
from src.modules.assistant.schemas import Generation

logger = logging.getLogger("LLMGateway")


class GatewayTimeout(TimeoutError):
    pass


class GatewayError(RuntimeError):
    """Mọi nhà cung cấp đều lỗi hoặc chưa cấu hình khóa."""


class ModelGateway(Protocol):
    def generate(self, prompt: str, *, system: str | None = None, model: str | None = None,
                 max_tokens: int = 1024, timeout_s: float = 20.0) -> Generation: ...


class EchoGateway:
    """Bản giả cho test/dev: trả lại đoạn đầu của prompt."""

    def generate(self, prompt: str, *, system: str | None = None, model: str | None = None,
                 max_tokens: int = 1024, timeout_s: float = 20.0) -> Generation:
        return Generation(text=prompt[:200], model="echo")


def _is_timeout(exc: BaseException) -> bool:
    name = type(exc).__name__.lower()
    return isinstance(exc, TimeoutError) or "timeout" in name


@lru_cache(maxsize=1)
def _dotenv() -> dict[str, str]:
    from dotenv import dotenv_values

    from src.core.config import Settings

    path = Settings.model_config.get("env_file")
    return {k: v for k, v in dotenv_values(path).items() if v} if path else {}


# Model có chế độ suy nghĩ bắt buộc: cần chừa thêm token và đặt mức suy nghĩ thấp (LLM_REASONING_EFFORT).
THINKING_MODEL_MARKERS = ("gemini-3", "gpt-5", "/o3", "/o4")
THINKING_TOKEN_HEADROOM = 3072


class LLMGateway:
    def __init__(self, openrouter_client: Any = None, gemini_client: Any = None,
                 tracer: Tracer | None = None, temperature: float = 0.0) -> None:
        self._or_client = openrouter_client
        self._gem_client = gemini_client
        self._tracer = tracer or default_tracer
        self._temperature = temperature  # 0: ứng dụng y tế, cần câu trả lời ổn định, bám nguồn, không sáng tạo

    # --- cấu hình (đọc lười) ---
    @staticmethod
    def _env(name: str, default: str = "") -> str:
        """Biến môi trường, nếu không có thì đọc file .env của dự án (pydantic-settings không export ra os.environ)."""
        return os.environ.get(name) or _dotenv().get(name) or default

    def _allowed_models(self) -> set[str]:
        from src.modules.knowledge.ingest.doc2query import model as d2q_model

        extra = {m.strip() for m in self._env("ALLOWED_LLM_MODELS").split(",") if m.strip()}
        return {self._env("OPENROUTER_MODEL", "openai/gpt-4o"), self.fast_model(),
                self._env("GEMINI_MODEL", self._env("LLM_CLINICAL_MODEL", "gemini-2.5-flash")),
                d2q_model(), *extra}

    def fast_model(self) -> str:
        """Model nhỏ cho bước dễ (phân loại intent, trích triệu chứng: JSON ngắn). Bước viết câu trả lời
        dùng OPENROUTER_MODEL vì phải trích nguyên văn nguồn để qua Output Guard."""
        return self._env("LLM_FAST_MODEL", "openai/gpt-4o-mini")

    def _gemini_models(self) -> list[str]:
        primary = self._env("GEMINI_MODEL", self._env("LLM_CLINICAL_MODEL", "gemini-2.5-flash"))
        extra = [m.strip() for m in self._env("GEMINI_FALLBACK_MODELS", "gemini-2.5-flash").split(",") if m.strip()]
        return list(dict.fromkeys([primary, *extra]))

    def resolve_model(self, model: str | None) -> str | None:
        if not model:
            return None
        if model in self._allowed_models():
            return model
        logger.warning("Bỏ qua model không nằm trong danh sách trắng: %s", model)
        return None

    def _openrouter(self, model: str, max_tokens: int, timeout_s: float):
        """LangChain chat model cho OpenRouter; None nếu chưa có khóa. Client tiêm sẵn (test) được dùng trực tiếp."""
        if self._or_client is not None:
            return self._or_client
        key = self._env("OPENROUTER_API_KEY")
        if not key:
            return None
        from langchain_openai import ChatOpenAI
        extra = {}
        if self.is_thinking_model(model):
            # Token suy nghĩ tính chung vào max_tokens: không chừa chỗ thì câu trả lời bị cắt cụt
            # (đo được: gemini-3.7-flash mức "low" dùng ~966 token suy nghĩ, câu trả lời bị cắt ở 1024).
            max_tokens += THINKING_TOKEN_HEADROOM
            extra["extra_body"] = {"reasoning": {"effort": self._env("LLM_REASONING_EFFORT", "minimal")}}
        return ChatOpenAI(model=model, api_key=key,
                          base_url=self._env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
                          temperature=self._temperature, max_tokens=max_tokens, timeout=timeout_s, max_retries=1,
                          **extra)

    @staticmethod
    def is_thinking_model(model: str) -> bool:
        """Model luôn suy nghĩ trước khi trả lời (không tắt hẳn được), trên OpenRouter."""
        m = (model or "").lower()
        return any(p in m for p in THINKING_MODEL_MARKERS)

    def _gemini(self, model: str, max_tokens: int, timeout_s: float):
        if self._gem_client is not None:
            return self._gem_client
        key = self._env("GEMINI_API_KEY")
        if not key:
            return None
        from langchain_google_genai import ChatGoogleGenerativeAI
        return ChatGoogleGenerativeAI(model=model, google_api_key=key, temperature=self._temperature,
                                      max_output_tokens=max_tokens, timeout=timeout_s, max_retries=1)

    # --- gọi ---
    def generate(self, prompt: str, *, system: str | None = None, model: str | None = None,
                 max_tokens: int = 1024, timeout_s: float = 20.0) -> Generation:
        prompt = default_pii_redactor.redact_text(prompt)  # A14: giảm định danh
        system = default_pii_redactor.redact_text(system) if system else None
        override = self.resolve_model(model)
        timed_out = False

        with self._tracer.span("llm.generate") as span:
            # 0. Model Gemini chỉ định trực tiếp
            # (tên kiểu "gemini-2.5-flash", không có "/"; "google/gemini-..." là model trên OpenRouter)
            if override and "gemini" in override.lower() and "/" not in override:
                text, to = self._invoke_gemini(override, prompt, system, max_tokens, timeout_s)
                timed_out = timed_out or to
                if text:
                    return Generation(text=text, model=override, trace_id=span.trace_id)

            # 1. OpenRouter
            target = override or self._env("OPENROUTER_MODEL", "openai/gpt-4o")
            text, to = self._invoke_openrouter(target, prompt, system, max_tokens, timeout_s)
            timed_out = timed_out or to
            if text:
                return Generation(text=text, model=target, trace_id=span.trace_id)

            # 2. Gemini: model chính rồi các model dự phòng (GEMINI_FALLBACK_MODELS, cách nhau dấu phẩy)
            for gem_model in self._gemini_models():
                text, to = self._invoke_gemini(gem_model, prompt, system, max_tokens, timeout_s)
                timed_out = timed_out or to
                if text:
                    return Generation(text=text, model=gem_model, trace_id=span.trace_id)

        if timed_out:
            raise GatewayTimeout(f"LLM không phản hồi trong {timeout_s}s")
        raise GatewayError("Không nhà cung cấp LLM nào trả lời (kiểm tra OPENROUTER_API_KEY/GEMINI_API_KEY).")

    @staticmethod
    def _messages(prompt: str, system: str | None) -> list:
        from langchain_core.messages import HumanMessage, SystemMessage
        return ([SystemMessage(content=system)] if system else []) + [HumanMessage(content=prompt)]

    @staticmethod
    def _invoke(chat, provider: str, model: str, prompt: str, system: str | None) -> tuple[str | None, bool]:
        """Gọi một chat model LangChain; trả (text | None, có_phải_timeout)."""
        if chat is None:
            return None, False
        try:
            msgs = LLMGateway._messages(prompt, system)
            callbacks = default_tracer.callbacks() if isinstance(chat, BaseChatModel) else []
            res = chat.invoke(msgs, config={"callbacks": callbacks}) if callbacks else chat.invoke(msgs)
            content = res.content
            if isinstance(content, list):  # một số model trả danh sách khối nội dung
                content = "".join(c.get("text", "") if isinstance(c, dict) else str(c) for c in content)
            text = content or ""
            if text.strip():
                return text, False
            logger.error("%s (%s) trả về nội dung rỗng.", provider, model)
        except Exception as exc:
            logger.exception("Lỗi gọi %s (%s).", provider, model)
            return None, _is_timeout(exc)
        return None, False

    def _invoke_openrouter(self, model: str, prompt: str, system: str | None,
                           max_tokens: int, timeout_s: float) -> tuple[str | None, bool]:
        return self._invoke(self._openrouter(model, max_tokens, timeout_s), "OpenRouter", model, prompt, system)

    def _invoke_gemini(self, model: str, prompt: str, system: str | None,
                       max_tokens: int, timeout_s: float) -> tuple[str | None, bool]:
        return self._invoke(self._gemini(model, max_tokens, timeout_s), "Gemini", model, prompt, system)
