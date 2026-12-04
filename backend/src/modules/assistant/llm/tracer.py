"""Adapter Langfuse an toàn: thiếu thư viện hoặc lỗi bất kỳ -> no-op im lặng."""
from __future__ import annotations

import contextlib
import os
from typing import Any, Iterator


_KEYS = ("LANGFUSE_PUBLIC_KEY", "LANGFUSE_SECRET_KEY", "LANGFUSE_HOST")


def _load_keys() -> bool:
    """Khóa Langfuse lấy từ biến môi trường, nếu không có thì từ file .env của dự án
    (pydantic-settings không export ra os.environ). Chép vào os.environ để SDK Langfuse đọc được."""
    if os.environ.get("LANGFUSE_TRACING", "").lower() in ("0", "false", "off"):
        return False
    try:
        from src.modules.assistant.llm.gateway import _dotenv
        env = _dotenv()
    except Exception:
        env = {}
    for k in _KEYS:
        if not os.environ.get(k) and env.get(k):
            os.environ[k] = env[k]
    return bool(os.environ.get("LANGFUSE_PUBLIC_KEY") and os.environ.get("LANGFUSE_SECRET_KEY"))


class _Span:
    def __init__(self, inner: Any = None) -> None:
        self._inner = inner
        self.trace_id: str | None = getattr(inner, "trace_id", None) if inner is not None else None

    def update(self, **kwargs: Any) -> None:
        if self._inner is None:
            return
        try:
            self._inner.update(**kwargs)
        except Exception:
            pass


class Tracer:
    def __init__(self) -> None:
        self._client: Any = None
        self._tried = False

    def _get_client(self) -> Any:
        if self._tried:
            return self._client
        self._tried = True
        if not _load_keys():
            return None
        try:
            from langfuse import Langfuse  # type: ignore
            self._client = Langfuse()
        except Exception:
            self._client = None
        return self._client

    @contextlib.contextmanager
    def span(self, name: str, **attrs: Any) -> Iterator[_Span]:
        cm = None
        inner = None
        try:
            client = self._get_client()
            if client is not None:
                cm = client.start_as_current_span(name=name, **attrs)
                inner = cm.__enter__()
        except Exception:
            cm, inner = None, None
        try:
            yield _Span(inner)
        finally:
            if cm is not None:
                try:
                    cm.__exit__(None, None, None)
                except Exception:
                    pass


    def callbacks(self) -> list[Any]:
        """LangChain callback của Langfuse (ghi model, token, chi phí từng lần gọi LLM); [] nếu tắt."""
        if self._get_client() is None:
            return []
        try:
            from langfuse.langchain import CallbackHandler  # type: ignore
            return [CallbackHandler()]
        except Exception:
            return []

    def flush(self) -> None:
        if self._client is not None:
            try:
                self._client.flush()
            except Exception:
                pass


default_tracer = Tracer()
