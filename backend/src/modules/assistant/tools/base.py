"""Hợp đồng Tool (C4-CODE mục 2). Tool là cửa duy nhất để pipeline AI chạm dữ liệu nghiệp vụ."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from pydantic import BaseModel

from src.core.security import AuthContext
from src.modules.assistant.schemas import ToolResult


class ToolPermissionError(PermissionError):
    """Tool từ chối vì ctx không có quyền: dừng plan, fallback, ghi care_events(TU_CHOI_QUYEN)."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    args_schema: dict  # JSON schema, đưa cho planner


class Tool(Protocol):
    name: str
    description: str
    args_schema: type[BaseModel]

    def run(self, args: BaseModel, ctx: AuthContext) -> ToolResult:
        """Mỗi tool tự kiểm tra quyền theo ctx (A02); không tin tham số từ template/LLM."""
        ...
