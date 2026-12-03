"""Truy vấn chat_conversations, chat_messages (A09). ai_summaries: TODO khi làm summarizer."""
from __future__ import annotations

from dataclasses import asdict
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from src.modules.assistant.models import ChatConversation, ChatMessage
from src.modules.assistant.schemas import ChatReply


def get_or_create_conversation(s: Session, ma: UUID | None, ma_benh_nhan: UUID, ma_dot: UUID | None,
                               tieu_de: str) -> ChatConversation:
    if ma is not None:
        conv = s.get(ChatConversation, ma)
        if conv is not None and conv.ma_benh_nhan == ma_benh_nhan:
            return conv
    conv = ChatConversation(ma_benh_nhan=ma_benh_nhan, ma_dot=ma_dot, tieu_de=tieu_de[:80])
    s.add(conv)
    s.flush()
    return conv


def get_conversation(s: Session, ma: UUID) -> ChatConversation | None:
    return s.get(ChatConversation, ma)


def _next_order(s: Session, ma_hoi_thoai: UUID) -> int:
    return (s.scalar(select(func.max(ChatMessage.thu_tu)).where(ChatMessage.ma_hoi_thoai == ma_hoi_thoai)) or 0) + 1


def add_user_message(s: Session, ma_hoi_thoai: UUID, text: str) -> ChatMessage:
    m = ChatMessage(ma_hoi_thoai=ma_hoi_thoai, thu_tu=_next_order(s, ma_hoi_thoai), vai_tro_nguoi_gui="benh_nhan",
                    noi_dung=text, trang_thai_an_toan="DUOC_PHEP")
    s.add(m)
    s.flush()
    return m


def add_reply(s: Session, ma_hoi_thoai: UUID, reply: ChatReply) -> ChatMessage:
    m = ChatMessage(
        ma_hoi_thoai=ma_hoi_thoai, thu_tu=_next_order(s, ma_hoi_thoai), vai_tro_nguoi_gui="tro_ly",
        noi_dung=reply.text, intent=reply.intent.value if reply.intent else None,
        trang_thai_an_toan=reply.safety_status.value, cache_layer=reply.cache_layer.value,
        plan_cache=reply.plan_cache.value, citations=[asdict(c) for c in reply.citations],
        guard_result=reply.guard_result, do_tre_ms=reply.latency_ms, ai_trace_id=reply.ai_trace_id,
    )
    s.add(m)
    s.flush()
    return m


def list_conversations(s: Session, ma_benh_nhan: UUID) -> list[ChatConversation]:
    return list(s.scalars(select(ChatConversation).where(ChatConversation.ma_benh_nhan == ma_benh_nhan)
                          .order_by(ChatConversation.tao_luc.desc())))


def list_messages(s: Session, ma_hoi_thoai: UUID) -> list[ChatMessage]:
    return list(s.scalars(select(ChatMessage).where(ChatMessage.ma_hoi_thoai == ma_hoi_thoai)
                          .order_by(ChatMessage.thu_tu)))
