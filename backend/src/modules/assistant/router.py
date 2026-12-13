"""API chat (A09): POST /chat, POST /chat/stream (SSE tiến trình), GET /conversations, GET /conversations/{ma}/messages;
trao đổi nhân viên - bệnh nhân theo hồ sơ: GET/POST /cases/{ma}/messages."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict
from functools import lru_cache
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.db import get_db
from src.core.errors import Forbidden, NotFound
from src.core.security import AuthContext, get_ctx
from src.modules.assistant import repository as repo
from src.modules.assistant import staff_chat
from src.modules.assistant.guards import red_flags
from src.modules.assistant.schemas import ChatTurn

router = APIRouter(tags=["assistant"])
logger = logging.getLogger(__name__)


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)
    conversation_id: UUID | None = None
    # Nút thao tác gửi thẳng action_type (text = nhãn nút). Ngoài whitelist thì bị bỏ qua, xử lý như câu thường.
    action_type: str | None = Field(default=None, max_length=64)


@lru_cache
def _seed_cache():
    from src.modules.cache.seeds import SeedCache
    return SeedCache()  # chỉ đọc danh sách FAQ / menu, không nhúng


@lru_cache
def _orchestrator():
    from src.modules.assistant.factory import build_orchestrator
    return build_orchestrator()


def _require_patient(ctx: AuthContext) -> UUID:
    if ctx.role != "benh_nhan" or ctx.patient_id is None:
        raise Forbidden("Chỉ bệnh nhân dùng trợ lý chat.")
    return ctx.patient_id


def _start_turn(body: ChatIn, ctx: AuthContext, db: Session) -> tuple[UUID, dict | None]:
    """Mở/lấy hội thoại. Trả (mã hội thoại, câu trả lời sẵn nếu tin được chuyển cho nhân viên)."""
    ma_bn = _require_patient(ctx)
    conv = repo.get_or_create_conversation(db, body.conversation_id, ma_bn, ctx.ma_dot, body.text)
    ma_ho_so = staff_chat.active_case_for_conversation(db, conv.ma)
    if ma_ho_so is not None and not red_flags.detect(body.text):
        # Đang trao đổi với nhân viên: tin gửi cho nhân viên, trợ lý không chen vào.
        repo.add_patient_case_message(db, conv.ma, body.text, ma_ho_so)
        db.commit()
        return conv.ma, {"text": "", "intent": None, "citations": [], "chuyen_nhan_vien": True,
                         "ma_ho_so": str(ma_ho_so), "conversation_id": str(conv.ma)}
    db.commit()
    return conv.ma, None


def _reply_body(reply, ma_hoi_thoai: UUID) -> dict:
    out = asdict(reply)
    out["conversation_id"] = str(ma_hoi_thoai)
    return out


@router.post("/chat")
def chat(body: ChatIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    ma_hoi_thoai, forwarded = _start_turn(body, ctx, db)
    if forwarded:
        return forwarded
    reply = _orchestrator().handle(ChatTurn(ma_hoi_thoai, body.text, body.action_type), ctx)  # lưu tin nhắn trong node finalize
    return _reply_body(reply, ma_hoi_thoai)


def _sse(event: str, data: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


@router.post("/chat/stream")
def chat_stream(body: ChatIn, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    """Như POST /chat nhưng trả SSE: `step` khi mỗi node của đồ thị xong (để giao diện hiện tiến trình),
    rồi `final` với đúng nội dung POST /chat trả về. Không stream token: câu trả lời chỉ gửi sau Output Guard."""
    ma_hoi_thoai, forwarded = _start_turn(body, ctx, db)

    def events():
        if forwarded:
            yield _sse("final", forwarded)
            return
        try:
            for kind, value in _orchestrator().handle_stream(ChatTurn(ma_hoi_thoai, body.text, body.action_type), ctx):
                if kind == "node":
                    yield _sse("step", {"node": value})
                else:
                    yield _sse("final", _reply_body(value, ma_hoi_thoai))
        except Exception:
            logger.exception("Lỗi khi stream lượt chat.")
            yield _sse("error", {"detail": "Trợ lý đang gặp sự cố. Vui lòng thử lại."})

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/chat/faq")
def chat_faq(ctx: AuthContext = Depends(get_ctx)):
    """Chip "Câu hỏi thường gặp" (câu seed ANSWER, bấm = gửi nguyên văn -> trúng L1) và menu thao tác
    (TEMPLATE / PLAN gửi câu seed; ACTION gửi action_type)."""
    _require_patient(ctx)
    sc = _seed_cache()
    return {"faq": sc.faq(), "menu": sc.menu()}


@router.get("/conversations")
def conversations(ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    ma_bn = _require_patient(ctx)
    return [{"ma": c.ma, "tieu_de": c.tieu_de, "tao_luc": c.tao_luc,
             "dang_trao_doi_nhan_vien": staff_chat.active_case_for_conversation(db, c.ma) is not None}
            for c in repo.list_conversations(db, ma_bn)]


@router.get("/conversations/{ma}/messages")
def messages(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    ma_bn = _require_patient(ctx)
    c = repo.get_conversation(db, ma)
    if c is None or c.ma_benh_nhan != ma_bn:
        raise NotFound("Không tìm thấy hội thoại.")
    return staff_chat.serialize(db, repo.list_messages(db, ma))


class StaffMessageIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


@router.get("/cases/{ma}/messages")
def case_messages(ma: UUID, ctx: AuthContext = Depends(get_ctx), db: Session = Depends(get_db)):
    return staff_chat.list_case_messages(ctx, db, ma)


@router.post("/cases/{ma}/messages")
def send_case_message(ma: UUID, body: StaffMessageIn, ctx: AuthContext = Depends(get_ctx),
                      db: Session = Depends(get_db)):
    out = staff_chat.send_staff_message(ctx, db, ma, body.text.strip())
    db.commit()
    return out
