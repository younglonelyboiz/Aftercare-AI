"""Hub realtime: publish từ luồng khác tới subscriber trong event loop, và chỉ phát sau khi session commit."""
from __future__ import annotations

import asyncio
import threading

from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from src.modules.assistant import realtime
from src.modules.assistant.realtime import RealtimeHub


def test_publish_from_thread_reaches_subscriber():
    hub = RealtimeHub()

    async def main():
        async with hub.subscribe("conv:1") as q, hub.subscribe("conv:2") as other:
            assert hub.subscriber_count("conv:1") == 1
            t = threading.Thread(target=hub.publish, args=("conv:1", {"type": "tin_nhan_moi"}))
            t.start()
            t.join()
            got = await asyncio.wait_for(q.get(), 1)
            assert got == {"type": "tin_nhan_moi"}
            assert other.empty()
        assert hub.subscriber_count("conv:1") == 0  # rời subscribe thì dọn

    asyncio.run(main())


def test_publish_without_subscriber_is_noop():
    assert RealtimeHub().publish("case:x", {"type": "tin_nhan_moi"}) == 0


def test_full_queue_drops_event_without_error(monkeypatch):
    monkeypatch.setattr(realtime, "QUEUE_SIZE", 1)
    hub = RealtimeHub()

    async def main():
        async with hub.subscribe("t") as q:
            hub.publish("t", {"n": 1})
            hub.publish("t", {"n": 2})
            await asyncio.sleep(0)
            assert q.qsize() == 1 and (await q.get()) == {"n": 1}

    asyncio.run(main())


def _drain_after_commit(commit: bool) -> list[dict]:
    async def main():
        async with realtime.hub.subscribe(realtime.conversation_topic("abc")) as q:
            with Session(create_engine("sqlite://")) as s:
                s.execute(text("select 1"))  # mở giao dịch như khi đã ghi tin nhắn
                realtime.notify_new_message(s, ma_hoi_thoai="abc")
                await asyncio.sleep(0)
                assert q.empty()  # chưa commit: chưa phát
                s.commit() if commit else s.rollback()
            await asyncio.sleep(0.01)
            out = []
            while not q.empty():
                out.append(q.get_nowait())
            return out

    return asyncio.run(main())


def test_notify_publishes_only_after_commit():
    assert _drain_after_commit(True) == [{"type": "tin_nhan_moi", "conversation_id": "abc"}]


def test_rollback_drops_pending_events():
    assert _drain_after_commit(False) == []


def test_case_topic_payload():
    async def main():
        async with realtime.hub.subscribe(realtime.case_topic("h1")) as q:
            with Session(create_engine("sqlite://")) as s:
                realtime.notify_new_message(s, ma_ho_so="h1")
                s.commit()
            return await asyncio.wait_for(q.get(), 1)

    assert asyncio.run(main()) == {"type": "tin_nhan_moi", "ma_ho_so": "h1"}
