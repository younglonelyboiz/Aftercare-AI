"""API chat (A09): POST /chat, GET /conversations, GET /conversations/{ma}/messages."""
from __future__ import annotations

from dataclasses import asdict
from functools import lru_cache
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext, get_ctx
from src.modules.assistant import repository as repo
from src.modules.assistant.schemas import ChatTurn

router = APIRouter(tags=["assistant"])


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None


@lru_cache
def _orchestrator():
    from src.modules.assistant.factory import build_orchestrator
    return build_orchestrator()


def _require_patient(ctx: AuthContext) -> UUID:
    if ctx.role != "benh_nhan" or ctx.patient_id is None:
        raise Forbidden("Chỉ bệnh nhân dùng trợ lý chat.")
    return ctx.patient_id


@router.post("/chat")
def chat(body: ChatIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    ma_bn = _require_patient(ctx)
    conv = repo.get_or_create_conversation(db, body.conversation_id, ma_bn, ctx.ma_dot, body.text)
    db.commit()
    reply = _orchestrator().handle(ChatTurn(conv.ma, body.text), ctx)  # lưu tin nhắn trong node finalize
    out = asdict(reply)
    out["conversation_id"] = str(conv.ma)
    return out


@router.get("/conversations")
def conversations(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    ma_bn = _require_patient(ctx)
    return [{"ma": c.ma, "tieu_de": c.tieu_de, "tao_luc": c.tao_luc} for c in repo.list_conversations(db, ma_bn)]


@router.get("/conversations/{ma}/messages")
def messages(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    ma_bn = _require_patient(ctx)
    c = repo.get_conversation(db, ma)
    if c is None or c.ma_benh_nhan != ma_bn:
        raise NotFound("Không tìm thấy hội thoại.")
    return [{"thu_tu": m.thu_tu, "vai_tro": m.vai_tro_nguoi_gui, "noi_dung": m.noi_dung, "intent": m.intent,
             "citations": m.citations, "tao_luc": m.tao_luc} for m in repo.list_messages(db, ma)]
