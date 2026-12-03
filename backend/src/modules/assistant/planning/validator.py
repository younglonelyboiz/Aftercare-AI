"""PlanTemplateValidator (ADR-002 mục 3 bước 7, mục 4).

Template chỉ được chứa: tên tool trong allowlist, placeholder `{ctx.*}`/`{slot.*}`,
và hằng số trong ALLOWED_CONSTANTS. Bất kỳ literal nào khác (uuid, ngày, số đo,
tên thuốc...) → từ chối, không lưu.
"""
from __future__ import annotations

import re
from typing import Any, Iterable

from src.modules.assistant.schemas import PlanStep

PLACEHOLDER = re.compile(r"^\{(ctx|slot)\.[a-z_][a-z0-9_]*\}$")
ALLOWED_CTX = {"ma_dot", "patient_id", "user_id"}
# Hằng số "kiểu dáng" được phép giữ nguyên trong template.
ALLOWED_CONSTANTS: set[str] = {"liet_ke_thuoc", "tom_tat", "giai_thich"}


class TemplateRejected(ValueError):
    pass


class PlanTemplateValidator:
    def __init__(self, allowed_tools: Iterable[str]) -> None:
        self._tools = set(allowed_tools)

    def validate(self, steps: Iterable[PlanStep], slots: dict[str, Any]) -> None:
        steps = list(steps)
        if not steps:
            raise TemplateRejected("template rỗng")
        for i, step in enumerate(steps):
            if step.tool not in self._tools:
                raise TemplateRejected(f"bước {i}: tool ngoài allowlist: {step.tool}")
            for key, val in step.args.items():
                self._check_value(f"bước {i}.{key}", val, slots)

    def _check_value(self, where: str, val: Any, slots: dict[str, Any]) -> None:
        if isinstance(val, str) and PLACEHOLDER.match(val):
            scope, name = val[1:-1].split(".", 1)
            if scope == "ctx" and name not in ALLOWED_CTX:
                raise TemplateRejected(f"{where}: ctx.{name} không được phép")
            if scope == "slot" and name not in slots:
                raise TemplateRejected(f"{where}: slot.{name} chưa khai báo")
            return
        if isinstance(val, (list, tuple)):
            for v in val:
                self._check_value(where, v, slots)
            return
        if val is None or isinstance(val, bool):
            return
        if isinstance(val, str) and val in ALLOWED_CONSTANTS:
            return
        raise TemplateRejected(f"{where}: còn literal {val!r}")
