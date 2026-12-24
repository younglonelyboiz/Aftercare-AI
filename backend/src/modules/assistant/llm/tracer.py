"""Adapter Langfuse an toàn: thiếu thư viện hoặc lỗi bất kỳ -> no-op im lặng."""
from __future__ import annotations

import contextlib
import json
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


def _mask(*, data: Any, **_: Any) -> Any:
    """Che định danh trong input/output/metadata trước khi gửi trace ra ngoài (INV-6).

    State của đồ thị chứa dataclass, message LangChain...: đưa về JSON thuần trước để bộ che duyệt được
    mọi chuỗi. Hàm này ném lỗi thì SDK thay toàn bộ nội dung bằng chuỗi cố định, không gửi bản gốc."""
    if data is None:
        return None
    from langfuse._utils.serializer import EventSerializer  # type: ignore
    from src.modules.assistant.llm.pii_redactor import default_pii_redactor
    return default_pii_redactor._scrub_value(json.loads(json.dumps(data, cls=EventSerializer)))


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
            self._client = Langfuse(mask=_mask)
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
                cm = client.start_as_current_observation(name=name, **attrs)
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

            class _MaskedHandler(CallbackHandler):
                """`mask` của SDK không che status_message; nội dung exception có thể chứa tin nhắn gốc."""

                def _get_error_level_and_status_message(self, error: BaseException) -> tuple[str, str]:
                    level, message = super()._get_error_level_and_status_message(error)
                    return level, _mask(data=message)

            return [_MaskedHandler()]
        except Exception:
            return []

    def flush(self) -> None:
        if self._client is not None:
            try:
                self._client.flush()
            except Exception:
                pass


default_tracer = Tracer()
