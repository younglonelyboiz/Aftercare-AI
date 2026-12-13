from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.security import AuthContext, get_ctx
from src.modules.care import service
from src.modules.care.schemas import ChangeDoctorIn, DischargeIn, EndIn, EpisodeCreate, ExtendIn, FollowUpIn, PlanDraftIn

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


@router.post("/episodes/{ma_dot}/extend")
def extend_episode(ma_dot: UUID, body: ExtendIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.extend_episode(ctx, ma_dot, body.ket_thuc_du_kien, body.ly_do, db)
    db.commit()
    return out


@router.post("/episodes/{ma_dot}/end")
def end_episode(ma_dot: UUID, body: EndIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.end_episode(ctx, ma_dot, body.ly_do, db)
    db.commit()
    return out


@router.put("/episodes/{ma_dot}/follow-up")
def set_follow_up(ma_dot: UUID, body: FollowUpIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Bác sĩ phụ trách đặt / đổi lịch tái khám."""
    out = service.set_follow_up(ctx, ma_dot, body, db)
    db.commit()
    return out


@router.post("/episodes/{ma_dot}/follow-up/cancel")
def cancel_follow_up(ma_dot: UUID, body: EndIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Bác sĩ phụ trách hủy lịch tái khám (cần lý do)."""
    out = service.cancel_follow_up(ctx, ma_dot, body.ly_do, db)
    db.commit()
    return out


@router.post("/episodes/{ma_dot}/attending-doctor")
def change_doctor(ma_dot: UUID, body: ChangeDoctorIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    out = service.change_attending_doctor(ctx, ma_dot, body.ma_bac_si, db)
    db.commit()
    return out


@router.post("/discharge", status_code=201)
def discharge(body: DischargeIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Bác sĩ xuất viện bệnh nhân: tạo đợt + kế hoạch đã duyệt (+ tài khoản, mật khẩu tạm trả một lần)."""
    out = service.discharge(ctx, body, db)
    db.commit()
    return out


@router.get("/my-episodes")
def my_episodes(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Bác sĩ: các đợt mình phụ trách (kèm tên bệnh nhân) để xem lại sau xuất viện."""
    return service.list_my_episodes(ctx, db)
