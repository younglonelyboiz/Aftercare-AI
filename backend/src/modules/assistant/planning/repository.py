"""Lưu/đọc `agent_plan_templates` (hiện thực PlanTemplateStore, ADR-002).

- DbPlanTemplateStore: bảng thật. Tra exact theo khoa_plan; nếu không có thì tra gần đúng
  bằng embedding của task_keywords (cùng intent, cùng versions, chưa vô hiệu, chưa hết hạn).
- InMemoryPlanTemplateStore: cho test.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Callable

from sqlalchemy import select, update

from src.modules.assistant.planning.models import AgentPlanTemplate
from src.modules.assistant.schemas import Intent, PlanStep, PlanTemplate

TTL = timedelta(days=30)
MIN_USES_FOR_QUALITY = 5
MIN_SUCCESS_RATE = 0.8  # dưới ngưỡng thì vo_hieu_luc (ADR-002 mục 3, đánh giá chất lượng template)


def _to_json(t: PlanTemplate) -> dict:
    return {"steps": [{"tool": s.tool, "args": s.args} for s in t.steps], "slots": t.slots}


def _from_row(r: AgentPlanTemplate) -> PlanTemplate:
    body = r.plan_template
    return PlanTemplate(id=r.ma, intent=Intent(r.intent),
                        steps=tuple(PlanStep(s["tool"], s.get("args", {})) for s in body["steps"]),
                        slots=body.get("slots", {}), versions=r.versions)


class DbPlanTemplateStore:
    def __init__(self, session_factory: Callable | None = None, embed: Callable[[str], list[float]] | None = None,
                 near_threshold: float = 0.92) -> None:
        if session_factory is None:
            from src.core.db import get_session_factory
            session_factory = get_session_factory()
        if embed is None:
            from src.modules.knowledge import service as knowledge_service
            embed = knowledge_service.embed
        self._sf, self._embed, self._near = session_factory, embed, near_threshold

    def _active(self):
        now = datetime.now(timezone.utc)
        return (AgentPlanTemplate.vo_hieu_luc.is_(None)) & (AgentPlanTemplate.het_han_luc > now)

    def get_by_key(self, khoa_plan: str) -> PlanTemplate | None:
        with self._sf() as s:
            r = s.scalar(select(AgentPlanTemplate).where(AgentPlanTemplate.khoa_plan == khoa_plan, self._active()))
            return _from_row(r) if r else None

    def get_nearest(self, intent: Intent, keywords: list[str], versions: dict) -> PlanTemplate | None:
        vec = self._embed(" ".join(keywords))
        dist = AgentPlanTemplate.embedding.cosine_distance(vec)
        with self._sf() as s:
            row = s.execute(
                select(AgentPlanTemplate, dist.label("d"))
                .where(AgentPlanTemplate.intent == intent.value, AgentPlanTemplate.versions == versions, self._active())
                .order_by(dist).limit(1)).first()
            if row is None or (1 - row.d) < self._near:
                return None
            return _from_row(row[0])

    def save(self, khoa_plan: str, template: PlanTemplate, task_keywords: list[str]) -> None:
        from sqlalchemy.dialects.postgresql import insert

        vec = self._embed(" ".join(task_keywords))
        with self._sf() as s:
            s.execute(insert(AgentPlanTemplate).values(
                ma=template.id, khoa_plan=khoa_plan, intent=template.intent.value, task_keywords=task_keywords,
                embedding=vec, plan_template=_to_json(template), versions=template.versions,
                het_han_luc=datetime.now(timezone.utc) + TTL,
            ).on_conflict_do_nothing(index_elements=["khoa_plan"]))
            s.commit()

    def record_outcome(self, template_id: uuid.UUID, success: bool) -> None:
        T = AgentPlanTemplate
        with self._sf() as s:
            s.execute(update(T).where(T.ma == template_id).values(
                so_lan_dung=T.so_lan_dung + 1, so_lan_thanh_cong=T.so_lan_thanh_cong + int(success)))
            r = s.get(T, template_id)
            if r and r.so_lan_dung >= MIN_USES_FOR_QUALITY and r.so_lan_thanh_cong / r.so_lan_dung < MIN_SUCCESS_RATE:
                r.vo_hieu_luc = datetime.now(timezone.utc)
            s.commit()


class InMemoryPlanTemplateStore:
    def __init__(self) -> None:
        self._by_key: dict[str, PlanTemplate] = {}
        self.stats: dict[uuid.UUID, list[int]] = {}  # id → [so_lan_dung, so_lan_thanh_cong]

    def get_by_key(self, khoa_plan: str) -> PlanTemplate | None:
        return self._by_key.get(khoa_plan)

    def get_nearest(self, intent: Intent, keywords: list[str], versions: dict) -> PlanTemplate | None:
        return None

    def save(self, khoa_plan: str, template: PlanTemplate, task_keywords: list[str]) -> None:
        self._by_key.setdefault(khoa_plan, template)
        self.stats.setdefault(self._by_key[khoa_plan].id, [0, 0])

    def record_outcome(self, template_id: uuid.UUID, success: bool) -> None:
        s = self.stats.setdefault(template_id, [0, 0])
        s[0] += 1
        s[1] += int(success)
