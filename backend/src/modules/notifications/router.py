from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.notifications import service

router = APIRouter(prefix="/notifications", tags=["notifications"])


@router.get("")
def mine(chi_chua_doc: bool = False, limit: int = 50, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return service.list_mine(ctx, chi_chua_doc, limit, db)


@router.post("/{ma}/read")
def read(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.mark_read(ctx, ma, db)
    db.commit()
    return out
