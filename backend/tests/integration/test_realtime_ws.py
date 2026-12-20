"""WebSocket báo tin mới /ws/conversations/{ma} và /ws/cases/{ma} (Postgres thật)."""
from __future__ import annotations

from datetime import date
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from src.core.security import SESSION_COOKIE, encode_jwt
from src.modules.assistant import realtime
from tests.integration.conftest import DOT_MAI, NURSE_HA, USER_AN, USER_MAI

pytestmark = pytest.mark.integration
API = "/api/v1"


def _tok(sub, role):
    return encode_jwt({"sub": str(sub), "role": role, "quyen_bo_sung": []})


def _h(sub, role):
    return {"Authorization": f"Bearer {_tok(sub, role)}"}


DOCTOR_LAN_ANH = UUID("00000000-0000-0000-0000-000000000302")  # không phụ trách bệnh nhân Mai
MAI, AN, HA, LAN_ANH = (_h(USER_MAI, "benh_nhan"), _h(USER_AN, "benh_nhan"), _h(NURSE_HA, "dieu_duong"),
                        _h(DOCTOR_LAN_ANH, "bac_si"))


@pytest.fixture
def client(session):
    from src.main import app
    return TestClient(app)


def _red_case_claimed(client) -> str:
    r = client.post(f"{API}/episodes/{DOT_MAI}/checkins", headers=MAI, json={
        "du_lieu": {"pef": {"trang_thai": "co_du_lieu", "gia_tri": 150, "nguon": "benh_nhan_khai"}},
        "ngay_lich": date.today().isoformat(), "khoa_chong_trung": "realtime-ws-1"})
    assert r.status_code in (200, 201), r.text
    ma = client.get(f"{API}/cases", headers=HA).json()[0]["id"]
    assert client.post(f"{API}/cases/{ma}/claim", headers=HA).status_code == 200
    return ma


def _close_code(client, path, headers=None) -> int:
    with client.websocket_connect(path, headers=headers or {}) as ws:
        with pytest.raises(WebSocketDisconnect) as exc:
            ws.receive_json()
    return exc.value.code


def _next_event(ws) -> dict:
    for _ in range(5):  # bỏ qua ping giữ kết nối
        msg = ws.receive_json()
        if msg.get("type") != "ping":
            return msg
    raise AssertionError("không nhận được sự kiện")


def test_ws_rejects_anonymous_and_wrong_owner(client):
    assert _close_code(client, f"{API}/ws/conversations/{uuid4()}") == 4401
    assert _close_code(client, f"{API}/ws/conversations/{uuid4()}",
                       {"Authorization": "Bearer khong-hop-le"}) == 4401

    ma = _red_case_claimed(client)
    client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "Chào chị Mai"})
    conv = client.get(f"{API}/conversations", headers=MAI).json()[0]["ma"]
    # bệnh nhân khác, nhân viên, hội thoại không tồn tại: 4403
    assert _close_code(client, f"{API}/ws/conversations/{conv}", AN) == 4403
    assert _close_code(client, f"{API}/ws/conversations/{conv}", HA) == 4403
    assert _close_code(client, f"{API}/ws/conversations/{uuid4()}", MAI) == 4403
    # hồ sơ: bệnh nhân và bác sĩ không phụ trách không xem được
    assert _close_code(client, f"{API}/ws/cases/{ma}", MAI) == 4403
    assert _close_code(client, f"{API}/ws/cases/{ma}", LAN_ANH) == 4403
    # Origin lạ (trang khác mở WebSocket kèm cookie phiên)
    assert _close_code(client, f"{API}/ws/cases/{ma}", {**HA, "Origin": "https://evil.example"}) == 4403


def test_ws_receives_event_when_staff_and_patient_message(client, monkeypatch):
    monkeypatch.setattr(realtime, "PING_SECONDS", 2.0)
    ma = _red_case_claimed(client)

    with client.websocket_connect(f"{API}/ws/cases/{ma}", headers=HA) as case_ws:
        assert client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "Chị xịt thuốc chưa?"}).status_code == 200
        assert _next_event(case_ws) == {"type": "tin_nhan_moi", "ma_ho_so": ma}
        conv = client.get(f"{API}/conversations", headers=MAI).json()[0]["ma"]

        # bệnh nhân nối bằng cookie phiên (như trình duyệt), cùng origin với API
        cookie = {"cookie": f"{SESSION_COOKIE}={_tok(USER_MAI, 'benh_nhan')}", "origin": "http://testserver"}
        with client.websocket_connect(f"{API}/ws/conversations/{conv}", headers=cookie) as conv_ws:
            r = client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "Chị nhớ đo PEF nhé."})
            assert r.status_code == 200
            assert _next_event(conv_ws) == {"type": "tin_nhan_moi", "conversation_id": conv}
            assert _next_event(case_ws) == {"type": "tin_nhan_moi", "ma_ho_so": ma}

            # bệnh nhân trả lời: chuyển cho nhân viên, cả hai topic đều được báo
            r = client.post(f"{API}/chat", headers=MAI, json={"text": "Dạ em đo rồi", "conversation_id": conv})
            assert r.status_code == 200 and r.json()["chuyen_nhan_vien"] is True
            assert _next_event(case_ws) == {"type": "tin_nhan_moi", "ma_ho_so": ma}
            assert _next_event(conv_ws) == {"type": "tin_nhan_moi", "conversation_id": conv}

    # nhân viên xem lại bằng API GET sẵn có
    msgs = client.get(f"{API}/cases/{ma}/messages", headers=HA).json()["messages"]
    assert [m["vai_tro"] for m in msgs] == ["nhan_vien", "nhan_vien", "benh_nhan"]


def test_bot_reply_saved_notifies_conversation(client, session):
    """Trợ lý lưu xong câu trả lời: tab khác của bệnh nhân được báo (không gọi LLM, gọi thẳng store)."""
    from src.modules.assistant import repository as repo
    from src.modules.assistant.factory import DbChatStore
    from src.modules.assistant.schemas import ChatReply, ChatTurn
    from tests.integration.conftest import PATIENT_MAI

    conv = repo.get_or_create_conversation(session, None, PATIENT_MAI, DOT_MAI, "Hỏi trợ lý")
    session.commit()
    with client.websocket_connect(f"{API}/ws/conversations/{conv.ma}", headers=MAI) as ws:
        DbChatStore().save_reply(None, ChatTurn(conv.ma, "Xin chào"), ChatReply(text="Chào chị", intent=None))
        assert _next_event(ws) == {"type": "tin_nhan_moi", "conversation_id": str(conv.ma)}
