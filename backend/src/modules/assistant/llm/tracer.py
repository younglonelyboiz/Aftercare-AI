"""Adapter Langfuse an toàn: thiếu thư viện hoặc lỗi bất kỳ -> no-op im lặng."""
from __future__ import annotations

import contextlib
import os
from typing import Any, Iterator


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
        if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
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


default_tracer = Tracer()
