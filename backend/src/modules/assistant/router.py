"""API chat (A09): POST /chat, POST /chat/stream (SSE tiến trình), GET /chat/faq (chip FAQ + menu thao tác),
GET /conversations, GET /conversations/{ma}/messages;
trao đổi nhân viên - bệnh nhân theo hồ sơ: GET/POST /cases/{ma}/messages;
WebSocket báo tin mới: /ws/conversations/{ma} (bệnh nhân), /ws/cases/{ma} (nhân viên) - xem realtime.py."""
from __future__ import annotations

import contextvars
import json
import logging
from dataclasses import asdict
from functools import lru_cache
from typing import Iterator
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, WebSocket
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.db import get_db, get_session_factory
from src.core.errors import DomainError, Forbidden, NotFound, Unauthorized
from src.core.security import AuthContext, ctx_from_connection, get_ctx
from src.modules.assistant import realtime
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
        realtime.notify_new_message(db, ma_hoi_thoai=conv.ma, ma_ho_so=ma_ho_so)  # phát sau commit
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


def _same_context(gen: Iterator) -> Iterator:
    """Chạy mọi bước của generator trong cùng một context. Starlette chạy mỗi bước với một bản sao context
    riêng, làm span Langfuse mở trong generator không đóng được ("Failed to detach context")."""
    cv = contextvars.copy_context()
    done = object()
    try:
        while (item := cv.run(next, gen, done)) is not done:
            yield item
    finally:
        cv.run(gen.close)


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
            turn = ChatTurn(ma_hoi_thoai, body.text, body.action_type)
            for kind, value in _same_context(_orchestrator().handle_stream(turn, ctx)):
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


# ---------- WebSocket báo tin mới (thay polling) ----------
# Mã đóng riêng của ứng dụng (dải 4000-4999): client gặp 4401/4403 thì không thử kết nối lại, quay về polling.
WS_UNAUTHORIZED = 4401
WS_FORBIDDEN = 4403


def _origin_allowed(ws: WebSocket) -> bool:
    """Chống chiếm WebSocket từ trang khác (cookie phiên tự đi kèm khi bắt tay): Origin phải cùng host
    với request (sau nginx) hoặc nằm trong CORS_ORIGINS. Client không phải trình duyệt (không gửi Origin) thì cho qua."""
    origin = ws.headers.get("origin")
    if not origin:
        return True
    if origin in get_settings().cors_origins:
        return True
    # So tên host, bỏ cổng: nginx chuyển tiếp `Host $host` (không kèm cổng) khi web chạy ở cổng khác 80/443.
    host = ws.headers.get("host", "").rsplit(":", 1)[0].strip("[]").lower()
    return bool(host) and urlsplit(origin).hostname == host


def _ws_authorize(ws: WebSocket, check) -> int | None:
    """Xác thực (cookie phiên / Bearer, cùng logic get_ctx) rồi kiểm quyền. Trả mã đóng nếu từ chối, None nếu cho qua.
    Chạy trong threadpool vì resolver và check tra DB."""
    if not _origin_allowed(ws):
        return WS_FORBIDDEN
    try:
        ctx = ctx_from_connection(ws)
    except (HTTPException, Unauthorized):
        return WS_UNAUTHORIZED
    with get_session_factory()() as db:
        try:
            check(ctx, db)
        except DomainError:
            return WS_FORBIDDEN
    return None


async def _serve_ws(ws: WebSocket, check, topic: str) -> None:
    code = await run_in_threadpool(_ws_authorize, ws, check)
    if code is not None:
        # accept rồi mới đóng để trình duyệt nhận được mã 4401/4403 (đóng trước khi accept chỉ thấy 1006).
        await ws.accept()
        await ws.close(code=code)
        return
    async with realtime.hub.subscribe(topic) as queue:  # đăng ký trước accept: không lỡ sự kiện ngay sau khi nối
        await ws.accept()
        await realtime.pump(ws, queue)


def _check_conversation_owner(ma: UUID):
    def check(ctx: AuthContext, db: Session) -> None:
        ma_bn = _require_patient(ctx)
        c = repo.get_conversation(db, ma)
        if c is None or c.ma_benh_nhan != ma_bn:
            raise NotFound("Không tìm thấy hội thoại.")
    return check


def _check_case_reader(ma: UUID):
    def check(ctx: AuthContext, db: Session) -> None:
        staff_chat.ensure_can_read_case(ctx, db, ma)
    return check


@router.websocket("/ws/conversations/{ma}")
async def ws_conversation(websocket: WebSocket, ma: UUID):
    """Bệnh nhân sở hữu hội thoại nhận `{"type": "tin_nhan_moi", "conversation_id"}` rồi gọi lại
    GET /conversations/{ma}/messages. Rảnh thì nhận `{"type": "ping"}`."""
    await _serve_ws(websocket, _check_conversation_owner(ma), realtime.conversation_topic(ma))


@router.websocket("/ws/cases/{ma}")
async def ws_case(websocket: WebSocket, ma: UUID):
    """Nhân viên có quyền xem hồ sơ (cùng kiểm quyền GET /cases/{ma}/messages) nhận
    `{"type": "tin_nhan_moi", "ma_ho_so"}` rồi gọi lại GET /cases/{ma}/messages."""
    await _serve_ws(websocket, _check_case_reader(ma), realtime.case_topic(ma))
