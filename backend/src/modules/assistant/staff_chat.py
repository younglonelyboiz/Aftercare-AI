"""Trao đổi giữa nhân viên (điều dưỡng/bác sĩ) và bệnh nhân trong cùng hội thoại với trợ lý.

Tin nhân viên lưu ở chat_messages (vai_tro_nguoi_gui='nhan_vien', nguoi_gui_id, ma_ho_so), gắn với một hồ sơ ca.
- Điều dưỡng nhắn được khi đang giữ hồ sơ (DANG_XU_LY); bác sĩ phụ trách khi hồ sơ CHO_BAC_SI.
- Khi hồ sơ còn mở và đã có tin nhân viên trong hội thoại, tin bệnh nhân gửi tới nhân viên, trợ lý không trả lời
  (trừ khi có dấu hiệu cờ đỏ: trợ lý vẫn đưa hướng dẫn khẩn cấp).
- Hồ sơ đóng/hủy thì luồng trao đổi khóa, bệnh nhân quay lại nói chuyện với trợ lý.
"""
from __future__ import annotations

from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from src.core.errors import Conflict, Forbidden, NotFound
from src.core.events import record_event
from src.core.security import AuthContext
from src.modules.assistant import realtime
from src.modules.assistant import repository as repo
from src.modules.cases import service as cases_service
from src.modules.identity import service as identity_service
from src.modules.notifications import service as notifications_service

ROLE_LABEL = {"dieu_duong": "Điều dưỡng", "bac_si": "Bác sĩ"}


def _case(s: Session, ma_ho_so: UUID) -> dict:
    c = cases_service.get_case_internal(s, ma_ho_so)
    if c is None:
        raise NotFound("Không tìm thấy hồ sơ.")
    return c


def _ensure_can_read(ctx: AuthContext, c: dict) -> None:
    if ctx.role == "dieu_duong":
        return
    if ctx.role == "bac_si" and c["ma_bac_si_phu_trach"] == ctx.user_id:
        return
    raise Forbidden("Không có quyền xem trao đổi của hồ sơ này.")


def ensure_can_read_case(ctx: AuthContext, s: Session, ma_ho_so: UUID) -> None:
    """Kiểm quyền xem trao đổi của hồ sơ (dùng cho WebSocket /ws/cases/{ma}): NotFound / Forbidden như API GET."""
    _ensure_can_read(ctx, _case(s, ma_ho_so))


def can_write(ctx: AuthContext, c: dict) -> bool:
    if ctx.role == "dieu_duong":
        return c["trang_thai"] == "DANG_XU_LY" and c["nguoi_xu_ly_id"] == ctx.user_id
    if ctx.role == "bac_si":
        return c["trang_thai"] == "CHO_BAC_SI" and c["ma_bac_si_phu_trach"] == ctx.user_id
    return False


def _conversation_for_case(s: Session, c: dict, create: bool):
    conv = repo.conversation_of_case(s, c["id"])
    if conv is None and c.get("ma_tin_nhan"):
        m = repo.get_message(s, c["ma_tin_nhan"])
        conv = repo.get_conversation(s, m.ma_hoi_thoai) if m else None
    if conv is None:
        conv = repo.latest_conversation(s, c["ma_benh_nhan"], c["ma_dot"])
    if conv is None and create:
        conv = repo.get_or_create_conversation(s, None, c["ma_benh_nhan"], c["ma_dot"], "Trao đổi với nhân viên y tế")
    return conv


def serialize(s: Session, messages) -> list[dict]:
    """Tin nhắn kèm người gửi: trợ lý, bệnh nhân hoặc tên + vai trò nhân viên."""
    names = identity_service.get_display_names(s, {m.nguoi_gui_id for m in messages if m.nguoi_gui_id})
    out = []
    for m in messages:
        d = {"ma": m.ma, "thu_tu": m.thu_tu, "vai_tro": m.vai_tro_nguoi_gui, "noi_dung": m.noi_dung,
             "intent": m.intent, "citations": m.citations, "ma_ho_so": m.ma_ho_so, "tao_luc": m.tao_luc,
             "nguoi_gui": None}
        if m.nguoi_gui_id:
            ten, vai_tro = names.get(m.nguoi_gui_id, ("Nhân viên y tế", ""))
            d["nguoi_gui"] = {"ten": ten, "vai_tro": vai_tro, "nhan": ROLE_LABEL.get(vai_tro, "Nhân viên y tế")}
        out.append(d)
    return out


def list_case_messages(ctx: AuthContext, s: Session, ma_ho_so: UUID) -> dict:
    """Toàn bộ hội thoại gắn với hồ sơ (cả phần bệnh nhân nói với trợ lý trước đó, để nhân viên có ngữ cảnh)."""
    c = _case(s, ma_ho_so)
    _ensure_can_read(ctx, c)
    conv = _conversation_for_case(s, c, create=False)
    msgs = repo.list_messages(s, conv.ma) if conv else []
    return {"ma_ho_so": c["id"], "conversation_id": conv.ma if conv else None, "co_the_nhan": can_write(ctx, c),
            "messages": serialize(s, msgs)}


def send_staff_message(ctx: AuthContext, s: Session, ma_ho_so: UUID, text: str) -> dict:
    c = _case(s, ma_ho_so)
    _ensure_can_read(ctx, c)
    if not c["dang_mo"]:
        raise Conflict("Hồ sơ đã đóng, không gửi thêm tin nhắn.")
    if not can_write(ctx, c):
        raise Forbidden("Chỉ điều dưỡng đang giữ hồ sơ (hoặc bác sĩ phụ trách khi hồ sơ chờ bác sĩ) được nhắn.")
    conv = _conversation_for_case(s, c, create=True)
    m = repo.add_staff_message(s, conv.ma, text, ctx.user_id, c["id"])
    record_event(s, "NHAN_TIN_BENH_NHAN", ma_dot=c["ma_dot"], ma_ho_so=c["id"], nguoi_thuc_hien=ctx.user_id,
                 chi_tiet={"ma_tin_nhan": str(m.ma)})
    realtime.notify_new_message(s, ma_hoi_thoai=conv.ma, ma_ho_so=c["id"])  # phát sau khi router commit
    user = identity_service.get_user_id_of_patient(s, c["ma_benh_nhan"])
    if user is not None:
        label = ROLE_LABEL.get(ctx.role, "Nhân viên y tế")
        notifications_service.create(s, nguoi_nhan=user, loai="tin_nhan_moi",
                                     noi_dung=f"{label} vừa nhắn cho bạn: {text[:120]}",
                                     du_kien_gui=datetime.now(timezone.utc), khoa=f"tin:{m.ma}",
                                     ma_dot=c["ma_dot"], ma_ho_so=c["id"])
    return serialize(s, [m])[0]


def active_case_for_conversation(s: Session, ma_hoi_thoai: UUID) -> UUID | None:
    """Hồ sơ còn mở mà nhân viên đã nhắn trong hội thoại này: tin bệnh nhân sẽ gửi cho nhân viên."""
    last = repo.latest_case_message(s, ma_hoi_thoai)
    if last is None or last.ma_ho_so is None:
        return None
    c = cases_service.get_case_internal(s, last.ma_ho_so)
    return c["id"] if c and c["dang_mo"] else None
