from __future__ import annotations

from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.observation import service
from src.modules.observation.schemas import CheckinIn, FollowupIn, MedicationCorrectIn, MedicationTickIn, SymptomIn

router = APIRouter(tags=["observation"])


@router.post("/episodes/{ma_dot}/checkins")
def checkin(ma_dot: UUID, body: CheckinIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.submit_checkin(ctx, ma_dot, body, db)
    db.commit()
    return out


@router.post("/episodes/{ma_dot}/symptoms")
def symptom(ma_dot: UUID, body: SymptomIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.submit_symptom(ctx, ma_dot, body, db)
    db.commit()
    return out


@router.post("/episodes/{ma_dot}/medications")
def tick(ma_dot: UUID, body: MedicationTickIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.tick_medication(ctx, ma_dot, body, db)
    db.commit()
    return out


@router.get("/episodes/{ma_dot}/medications")
def medications(ma_dot: UUID, ngay: date | None = None, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_medication_logs(ctx, ma_dot, ngay, db)


@router.get("/episodes/{ma_dot}/observations")
def observations(ma_dot: UUID, limit: int = 50, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_observations(ctx, ma_dot, limit, db)


@router.patch("/medications/{ma_log}")
def correct_medication(ma_log: UUID, body: MedicationCorrectIn, ctx: AuthContext = Depends(get_ctx),
                       db: Session = Depends(get_db)):
    out = service.correct_medication_log(ctx, ma_log, body.dung_thuc_te_luc, db)
    db.commit()
    return out


@router.post("/observations/{ma_observation}/followup")
def followup(ma_observation: UUID, body: FollowupIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.submit_followup(ctx, ma_observation, body.du_lieu, db)
    db.commit()
    return out
