from __future__ import annotations

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

Loai = Literal["nhac_thuoc", "nhac_theo_doi", "ho_so_moi", "ket_thuc_dot", "tin_nhan_moi"]


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    ma: UUID
    loai: str
    noi_dung: str
    du_kien_gui: datetime
    trang_thai: str
    da_doc_luc: datetime | None = None
    ma_dot: UUID | None = None
