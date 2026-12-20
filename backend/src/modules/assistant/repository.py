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
        plan_cache=reply.plan_cache.value, citations=[{k: v for k, v in asdict(c).items() if v is not None} for c in reply.citations],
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


def add_staff_message(s: Session, ma_hoi_thoai: UUID, text: str, nguoi_gui: UUID, ma_ho_so: UUID) -> ChatMessage:
    m = ChatMessage(ma_hoi_thoai=ma_hoi_thoai, thu_tu=_next_order(s, ma_hoi_thoai), vai_tro_nguoi_gui="nhan_vien",
                    noi_dung=text, trang_thai_an_toan="DUOC_PHEP", nguoi_gui_id=nguoi_gui, ma_ho_so=ma_ho_so)
    s.add(m)
    s.flush()
    return m


def add_patient_case_message(s: Session, ma_hoi_thoai: UUID, text: str, ma_ho_so: UUID) -> ChatMessage:
    """Bệnh nhân trả lời nhân viên (không qua trợ lý)."""
    m = add_user_message(s, ma_hoi_thoai, text)
    m.ma_ho_so = ma_ho_so
    s.flush()
    return m


def get_message(s: Session, ma: UUID) -> ChatMessage | None:
    return s.get(ChatMessage, ma)


def latest_case_message(s: Session, ma_hoi_thoai: UUID) -> ChatMessage | None:
    """Tin nhân viên mới nhất trong hội thoại (để biết bệnh nhân đang trao đổi với ai)."""
    return s.scalar(select(ChatMessage).where(ChatMessage.ma_hoi_thoai == ma_hoi_thoai,
                                              ChatMessage.vai_tro_nguoi_gui == "nhan_vien")
                    .order_by(ChatMessage.thu_tu.desc()).limit(1))


def conversation_of_case(s: Session, ma_ho_so: UUID) -> ChatConversation | None:
    ma = s.scalar(select(ChatMessage.ma_hoi_thoai).where(ChatMessage.ma_ho_so == ma_ho_so).limit(1))
    return s.get(ChatConversation, ma) if ma else None


def latest_conversation(s: Session, ma_benh_nhan: UUID, ma_dot: UUID | None) -> ChatConversation | None:
    q = select(ChatConversation).where(ChatConversation.ma_benh_nhan == ma_benh_nhan)
    if ma_dot is not None:
        q = q.where(ChatConversation.ma_dot == ma_dot)
    return s.scalar(q.order_by(ChatConversation.tao_luc.desc()).limit(1))
