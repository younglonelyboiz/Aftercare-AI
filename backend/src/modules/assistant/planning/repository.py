"""Lưu/đọc `agent_plan_templates` (hiện thực PlanTemplateStore).

KHUNG: lưu trong bộ nhớ để test; TODO chuyển sang SQLAlchemy khi có models.
"""
from __future__ import annotations

import uuid

from src.modules.assistant.schemas import PlanTemplate


class InMemoryPlanTemplateStore:
    def __init__(self) -> None:
        self._by_key: dict[str, PlanTemplate] = {}
        self.stats: dict[uuid.UUID, list[int]] = {}  # id → [so_lan_dung, so_lan_thanh_cong]

    def get_by_key(self, khoa_plan: str) -> PlanTemplate | None:
        return self._by_key.get(khoa_plan)

    def save(self, khoa_plan: str, template: PlanTemplate, task_keywords: list[str]) -> None:
        self._by_key.setdefault(khoa_plan, template)
        self.stats.setdefault(self._by_key[khoa_plan].id, [0, 0])

    def record_outcome(self, template_id: uuid.UUID, success: bool) -> None:
        s = self.stats.setdefault(template_id, [0, 0])
        s[0] += 1
        s[1] += int(success)
