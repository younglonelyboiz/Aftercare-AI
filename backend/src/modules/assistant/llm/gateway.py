"""A14 — Model Gateway: điểm duy nhất gọi nhà cung cấp AI.

OpenRouter (ưu tiên) -> Gemini SDK (dự phòng). Giảm định danh (PII) trước khi gửi ra ngoài.
Khóa API đọc lười từ biến môi trường. Hết thời gian chờ -> GatewayTimeout.
"""
from __future__ import annotations

import inspect
import logging
import os
from functools import lru_cache
import time
from typing import Any, Protocol

from src.modules.assistant.llm.pii_redactor import default_pii_redactor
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


class LLMGateway:
    def __init__(self, openrouter_client: Any = None, gemini_client: Any = None,
                 tracer: Tracer | None = None, temperature: float = 0.2) -> None:
        self._or_client = openrouter_client
        self._gem_client = gemini_client
        self._tracer = tracer or default_tracer
        self._temperature = temperature

    # --- cấu hình (đọc lười) ---
    @staticmethod
    def _env(name: str, default: str = "") -> str:
        """Biến môi trường, nếu không có thì đọc file .env của dự án (pydantic-settings không export ra os.environ)."""
        return os.environ.get(name) or _dotenv().get(name) or default

    def _allowed_models(self) -> set[str]:
        extra = {m.strip() for m in self._env("ALLOWED_LLM_MODELS").split(",") if m.strip()}
        return {self._env("OPENROUTER_MODEL", "openai/gpt-4o"),
                self._env("GEMINI_MODEL", self._env("LLM_CLINICAL_MODEL", "gemini-2.5-flash")),
                *extra}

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

    def _openrouter(self, timeout_s: float):
        if self._or_client is None:
            key = self._env("OPENROUTER_API_KEY")
            if not key:
                return None
            from openai import OpenAI
            self._or_client = OpenAI(
                base_url=self._env("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1"),
                api_key=key, timeout=timeout_s, max_retries=1)
        return self._or_client

    def _gemini(self, timeout_s: float):
        if self._gem_client is None:
            key = self._env("GEMINI_API_KEY")
            if not key:
                return None
            from google import genai
            try:
                self._gem_client = genai.Client(api_key=key, http_options={"timeout": int(timeout_s * 1000)})
            except Exception:
                self._gem_client = genai.Client(api_key=key)
        return self._gem_client

    # --- gọi ---
    def generate(self, prompt: str, *, system: str | None = None, model: str | None = None,
                 max_tokens: int = 1024, timeout_s: float = 20.0) -> Generation:
        prompt = default_pii_redactor.redact_text(prompt)  # A14: giảm định danh
        system = default_pii_redactor.redact_text(system) if system else None
        override = self.resolve_model(model)
        timed_out = False

        with self._tracer.span("llm.generate") as span:
            # 0. Model Gemini chỉ định trực tiếp
            if override and "gemini" in override.lower() and not override.startswith("openrouter/"):
                text, to = self._invoke_gemini(override, prompt, system, timeout_s)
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
                text, to = self._invoke_gemini(gem_model, prompt, system, timeout_s)
                timed_out = timed_out or to
                if text:
                    return Generation(text=text, model=gem_model, trace_id=span.trace_id)

        if timed_out:
            raise GatewayTimeout(f"LLM không phản hồi trong {timeout_s}s")
        raise GatewayError("Không nhà cung cấp LLM nào trả lời (kiểm tra OPENROUTER_API_KEY/GEMINI_API_KEY).")

    def _invoke_openrouter(self, model: str, prompt: str, system: str | None,
                           max_tokens: int, timeout_s: float) -> tuple[str | None, bool]:
        client = self._openrouter(timeout_s)
        if client is None:
            return None, False
        messages = ([{"role": "system", "content": system}] if system else []) + \
                   [{"role": "user", "content": prompt}]
        try:
            res = client.chat.completions.create(model=model, messages=messages,
                                                 max_tokens=max_tokens, temperature=self._temperature,
                                                 timeout=timeout_s)
            text = res.choices[0].message.content or ""
            if text.strip():
                return text, False
            logger.error("OpenRouter (%s) trả về nội dung rỗng.", model)
        except Exception as exc:
            logger.exception("Lỗi gọi OpenRouter (%s).", model)
            return None, _is_timeout(exc)
        return None, False

    def _invoke_gemini(self, model: str, prompt: str, system: str | None,
                       timeout_s: float) -> tuple[str | None, bool]:
        client = self._gemini(timeout_s)
        if client is None:
            return None, False
        try:
            gen_fn = client.models.generate_content
            try:
                sig = inspect.signature(gen_fn)
                accepts_config = "config" in sig.parameters or any(
                    p.kind == inspect.Parameter.VAR_KEYWORD for p in sig.parameters.values())
            except (ValueError, TypeError):
                accepts_config = True
            contents = [{"role": "user", "parts": [{"text": prompt}]}]
            if accepts_config and system:
                res = gen_fn(model=model, contents=contents, config={"system_instruction": system})
            elif accepts_config:
                res = gen_fn(model=model, contents=contents)
            else:
                res = gen_fn(model=model, contents=prompt)
            text = getattr(res, "text", None) or ""
            if text.strip():
                return text, False
            logger.error("Gemini (%s) trả về nội dung rỗng.", model)
        except Exception as exc:
            logger.exception("Lỗi gọi Gemini (%s).", model)
            return None, _is_timeout(exc)
        return None, False
