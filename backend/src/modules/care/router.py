from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.care import service
from src.modules.care.schemas import EpisodeCreate, PlanDraftIn

router = APIRouter(tags=["care"])


@router.post("/episodes")
def create_episode(body: EpisodeCreate, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.create_episode(ctx, body, db)
    db.commit()
    return out


@router.get("/episodes/{ma_dot}")
def get_episode(ma_dot: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_episode(ctx, ma_dot, db)


@router.get("/episodes/{ma_dot}/plan")
def active_plan(ma_dot: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_active_plan(ctx, ma_dot, db)


@router.get("/episodes/{ma_dot}/plans")
def plans(ma_dot: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_plans(ctx, ma_dot, db)


@router.post("/episodes/{ma_dot}/plans")
def draft_plan(ma_dot: UUID, body: PlanDraftIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.draft_plan(ctx, ma_dot, body.noi_dung, body.ly_do_thay_doi, db)
    db.commit()
    return out


@router.post("/plans/{ma_ke_hoach}/approve")
def approve_plan(ma_ke_hoach: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.approve_plan(ctx, ma_ke_hoach, db)
    db.commit()
    return out
