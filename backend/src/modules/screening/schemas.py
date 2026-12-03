from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict


class ScreeningOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    ma_observation: UUID
    lan_danh_gia: int
    rule_version: str
    ket_qua: str
    ly_do: dict[str, Any]
    huong_dan_khan: str | None = None
    tao_luc: datetime
