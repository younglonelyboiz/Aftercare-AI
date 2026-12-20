"""Realtime cho trao đổi nhân viên y tế - bệnh nhân: hub pub/sub trong tiến trình + vòng gửi WebSocket.

Topic:
- `conv:<ma_hoi_thoai>`: bệnh nhân sở hữu hội thoại (mọi tab đang mở khung chat).
- `case:<ma_ho_so>`: nhân viên đang xem trao đổi của hồ sơ.

Sự kiện chỉ là tín hiệu gọn `{"type": "tin_nhan_moi", "conversation_id" | "ma_ho_so": ...}`; client nhận xong gọi lại
API GET sẵn có để tải tin, nên logic serialize và kiểm quyền chỉ nằm một chỗ (router/staff_chat).

Publish an toàn luồng: route sync chạy trong threadpool, mỗi subscriber nhớ event loop của nó và sự kiện được đẩy
vào bằng `loop.call_soon_threadsafe`. Nơi ghi DB dùng `publish_on_commit`: sự kiện chỉ phát sau khi session commit
thành công (rollback thì bỏ), để client không tải lại trước khi dữ liệu thật sự có trong DB.

HẠN CHẾ: hub nằm trong bộ nhớ một tiến trình, chỉ đúng khi uvicorn chạy `--workers 1` (như deploy/backend-entrypoint.sh).
Chạy nhiều worker/nhiều máy thì tin ghi ở worker này không tới WebSocket đang mở ở worker khác; khi đó cần chuyển
publish sang Redis pub/sub (REDIS_URL đã có trong config) và mỗi worker subscribe rồi đẩy vào hub cục bộ.
Client vẫn còn polling dự phòng nên mất sự kiện chỉ làm chậm, không mất tin.
"""
from __future__ import annotations

import asyncio
import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

EVENT_NEW_MESSAGE = "tin_nhan_moi"
PING_SECONDS = 25.0  # nhỏ hơn timeout đọc của proxy để kết nối rảnh không bị cắt
QUEUE_SIZE = 100     # sự kiện chỉ là tín hiệu tải lại: đầy hàng đợi thì bỏ bớt cũng không mất tin
_PENDING_KEY = "realtime_pending"


def conversation_topic(ma_hoi_thoai: UUID | str) -> str:
    return f"conv:{ma_hoi_thoai}"


def case_topic(ma_ho_so: UUID | str) -> str:
    return f"case:{ma_ho_so}"


class RealtimeHub:
    """Pub/sub theo topic trong một tiến trình. subscribe chạy trong event loop; publish gọi được từ luồng bất kỳ."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subs: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}

    @asynccontextmanager
    async def subscribe(self, topic: str) -> AsyncIterator[asyncio.Queue]:
        sub = (asyncio.get_running_loop(), asyncio.Queue(maxsize=QUEUE_SIZE))
        with self._lock:
            self._subs.setdefault(topic, set()).add(sub)
        try:
            yield sub[1]
        finally:
            with self._lock:
                subs = self._subs.get(topic)
                if subs is not None:
                    subs.discard(sub)
                    if not subs:
                        del self._subs[topic]

    def publish(self, topic: str, payload: dict) -> int:
        """Đẩy sự kiện tới mọi subscriber của topic. Trả số subscriber đã nhận lịch đẩy."""
        with self._lock:
            subs = list(self._subs.get(topic, ()))
        sent = 0
        for loop, queue in subs:
            try:
                loop.call_soon_threadsafe(_put, queue, dict(payload))
                sent += 1
            except RuntimeError:  # loop đã đóng: kết nối sắp được dọn trong finally của subscribe
                pass
        return sent

    def subscriber_count(self, topic: str) -> int:
        with self._lock:
            return len(self._subs.get(topic, ()))


def _put(queue: asyncio.Queue, payload: dict) -> None:
    try:
        queue.put_nowait(payload)
    except asyncio.QueueFull:
        logger.debug("Hàng đợi realtime đầy, bỏ sự kiện %s", payload)


hub = RealtimeHub()


# ---------- phát sau khi commit ----------

def publish_on_commit(session: Session, topic: str, payload: dict) -> None:
    """Hẹn phát sự kiện khi session commit thành công; rollback thì bỏ."""
    session.info.setdefault(_PENDING_KEY, []).append((topic, payload))


def notify_new_message(session: Session, ma_hoi_thoai: UUID | None = None, ma_ho_so: UUID | None = None) -> None:
    """Có tin nhắn mới: báo topic hội thoại (bệnh nhân) và/hoặc topic hồ sơ (nhân viên) sau khi commit."""
    if ma_hoi_thoai is not None:
        publish_on_commit(session, conversation_topic(ma_hoi_thoai),
                          {"type": EVENT_NEW_MESSAGE, "conversation_id": str(ma_hoi_thoai)})
    if ma_ho_so is not None:
        publish_on_commit(session, case_topic(ma_ho_so), {"type": EVENT_NEW_MESSAGE, "ma_ho_so": str(ma_ho_so)})


@event.listens_for(Session, "after_commit")
def _flush_pending(session: Session) -> None:
    for topic, payload in session.info.pop(_PENDING_KEY, ()):
        try:
            hub.publish(topic, payload)
        except Exception:  # realtime lỗi không được làm hỏng giao dịch đã commit
            logger.exception("Không phát được sự kiện realtime %s", topic)


@event.listens_for(Session, "after_soft_rollback")
def _drop_pending(session: Session, previous_transaction) -> None:
    if previous_transaction.parent is None:  # chỉ khi rollback giao dịch ngoài cùng
        session.info.pop(_PENDING_KEY, None)


# ---------- vòng gửi của một kết nối WebSocket ----------

async def _until_disconnect(websocket) -> None:
    """Đọc (và bỏ qua) tin client gửi lên cho tới khi client đóng kết nối."""
    while True:
        msg = await websocket.receive()
        if msg["type"] == "websocket.disconnect":
            return


async def pump(websocket, queue: asyncio.Queue) -> None:
    """Chuyển sự kiện từ hàng đợi xuống client; rảnh quá PING_SECONDS thì gửi `{"type": "ping"}` để giữ kết nối.
    Kết thúc khi client đóng hoặc gửi lỗi."""
    receiver = asyncio.create_task(_until_disconnect(websocket))
    try:
        while True:
            getter = asyncio.ensure_future(queue.get())
            done, _ = await asyncio.wait({getter, receiver}, timeout=PING_SECONDS,
                                         return_when=asyncio.FIRST_COMPLETED)
            if receiver in done:
                getter.cancel()
                return
            if getter in done:
                payload = getter.result()
            else:
                getter.cancel()
                payload = {"type": "ping"}
            await websocket.send_json(payload)
    except Exception:  # client mất kết nối giữa chừng (WebSocketDisconnect, lỗi ghi socket)
        return
    finally:
        receiver.cancel()
