from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.cases import service
from src.modules.cases.schemas import CancelIn, CloseIn, DecisionIn, EscalateIn, OpenCaseIn

router = APIRouter(prefix="/cases", tags=["cases"])


@router.post("")
def open_case(body: OpenCaseIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.open_case(ctx, body.loai, body.uu_tien, body.ly_do, db)
    db.commit()
    return out


@router.get("")
def list_open(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_open_cases(ctx, db)


@router.post("/{ma}/claim")
def claim(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.claim_case(ctx, ma, db)
    db.commit()
    return out


@router.post("/{ma}/release")
def release(ma: UUID, ly_do: str = "", ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.release_case(ctx, ma, ly_do, db)
    db.commit()
    return out


@router.post("/{ma}/escalate")
def escalate(ma: UUID, body: EscalateIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.escalate_to_doctor(ctx, ma, body.huong_dan_tiep_theo, db)
    db.commit()
    return out


@router.post("/{ma}/decision")
def decide(ma: UUID, body: DecisionIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.doctor_decide(ctx, ma, body.quyet_dinh, body.ma_ke_hoach_moi, db)
    db.commit()
    return out


@router.post("/{ma}/close")
def close(ma: UUID, body: CloseIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.close_case(ctx, ma, body.ket_qua_dong, db)
    db.commit()
    return out


@router.post("/{ma}/cancel")
def cancel(ma: UUID, body: CancelIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.cancel_case(ctx, ma, body.ly_do, db)
    db.commit()
    return out
