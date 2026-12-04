from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.screening import service

router = APIRouter(tags=["screening"])


@router.get("/observations/{ma_observation}/screening")
def get_result(ma_observation: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_result(ctx, ma_observation, db)


@router.post("/observations/{ma_observation}/rescreen")
def rescreen(ma_observation: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.rescreen(ctx, ma_observation, db)
    db.commit()
    return out
