from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.identity import service
from src.modules.identity.schemas import LoginIn, PatientOut, TokenOut, UserOut

router = APIRouter(tags=["identity"])


@router.post("/auth/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    return service.login(db, body.ten_dang_nhap, body.mat_khau)


@router.get("/me", response_model=UserOut)
def me(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_me(ctx, db)


@router.get("/patients", response_model=list[PatientOut])
def patients(limit: int = 50, offset: int = 0, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_patients(ctx, limit, offset, db)


@router.get("/patients/{ma_benh_nhan}", response_model=PatientOut)
def patient(ma_benh_nhan: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.get_patient(ctx, ma_benh_nhan, db)
