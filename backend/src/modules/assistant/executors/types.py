"""Kết quả executor độc lập; thất bại không tự sinh câu trả lời."""
from dataclasses import dataclass, field
from typing import Any, Literal

from src.modules.assistant.schemas import Evidence

FallbackReason = Literal['no_plan', 'episode_ended', 'permission', 'tool_error', 'unsupported']


@dataclass(frozen=True)
class ExecutorResult:
    ok: bool
    kind: Literal['TEMPLATE', 'ACTION'] | None
    code: str
    data: dict[str, Any] = field(default_factory=dict)
    text: str = ''
    evidence: tuple[Evidence, ...] = ()
    fallback_reason: FallbackReason | None = None
