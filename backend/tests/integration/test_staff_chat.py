"""Điều dưỡng / bác sĩ nhắn với bệnh nhân trong cùng hội thoại với trợ lý, theo hồ sơ ca (Postgres thật)."""
from __future__ import annotations

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from src.core.security import encode_jwt
from tests.integration.conftest import DOCTOR_HUY, DOT_MAI, NURSE_HA, NURSE_TUAN, USER_MAI

pytestmark = pytest.mark.integration
API = "/api/v1"


def _h(sub, role):
    return {"Authorization": f"Bearer {encode_jwt({'sub': str(sub), 'role': role, 'quyen_bo_sung': []})}"}


MAI, HA, TUAN, HUY = _h(USER_MAI, "benh_nhan"), _h(NURSE_HA, "dieu_duong"), _h(NURSE_TUAN, "dieu_duong"), _h(DOCTOR_HUY, "bac_si")


@pytest.fixture
def client(session):
    from src.main import app
    return TestClient(app)


def _red_case(client) -> str:
    r = client.post(f"{API}/episodes/{DOT_MAI}/checkins", headers=MAI, json={
        "du_lieu": {"pef": {"trang_thai": "co_du_lieu", "gia_tri": 150, "nguon": "benh_nhan_khai"}},
        "ngay_lich": date.today().isoformat(), "khoa_chong_trung": "staff-chat-1"})
    assert r.status_code in (200, 201), r.text
    cases = client.get(f"{API}/cases", headers=HA).json()
    assert len(cases) == 1
    return cases[0]["id"]


def test_nurse_and_patient_exchange_messages(client, session):
    ma = _red_case(client)

    # chưa nhận ca: xem được nhưng không nhắn được
    view = client.get(f"{API}/cases/{ma}/messages", headers=HA).json()
    assert view["co_the_nhan"] is False and view["messages"] == []
    assert client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "Chào chị"}).status_code == 403

    assert client.post(f"{API}/cases/{ma}/claim", headers=HA).status_code == 200
    r = client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "Chị Mai đã xịt Ventolin chưa ạ?"})
    assert r.status_code == 200, r.text
    assert r.json()["vai_tro"] == "nhan_vien" and r.json()["nguoi_gui"]["nhan"] == "Điều dưỡng"
    # điều dưỡng khác không giữ ca thì không nhắn được
    assert client.post(f"{API}/cases/{ma}/messages", headers=TUAN, json={"text": "x"}).status_code == 403

    # bệnh nhân thấy hội thoại, tin có tên người gửi, và có thông báo
    convs = client.get(f"{API}/conversations", headers=MAI).json()
    assert len(convs) == 1 and convs[0]["dang_trao_doi_nhan_vien"] is True
    msgs = client.get(f"{API}/conversations/{convs[0]['ma']}/messages", headers=MAI).json()
    assert msgs[-1]["nguoi_gui"]["nhan"] == "Điều dưỡng" and msgs[-1]["noi_dung"].startswith("Chị Mai")
    assert session.scalar(text("select count(*) from notifications where loai='tin_nhan_moi'")) == 1

    # bệnh nhân trả lời: đi tới điều dưỡng, trợ lý không trả lời (không gọi LLM)
    r = client.post(f"{API}/chat", headers=MAI, json={"text": "Dạ em xịt rồi, đỡ hơn", "conversation_id": convs[0]["ma"]})
    assert r.status_code == 200 and r.json()["chuyen_nhan_vien"] is True
    view = client.get(f"{API}/cases/{ma}/messages", headers=HA).json()
    assert [m["vai_tro"] for m in view["messages"]] == ["nhan_vien", "benh_nhan"]
    assert view["messages"][-1]["ma_ho_so"] == ma

    # ký đóng: luồng trao đổi khóa
    assert client.post(f"{API}/cases/{ma}/close", headers=HA, json={"ket_qua_dong": "Đã gọi, ổn định"}).status_code == 200
    assert client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "x"}).status_code == 409
    assert client.get(f"{API}/conversations", headers=MAI).json()[0]["dang_trao_doi_nhan_vien"] is False


def test_doctor_can_message_when_case_waits_for_doctor(client, session):
    ma = _red_case(client)
    client.post(f"{API}/cases/{ma}/claim", headers=HA)
    assert client.post(f"{API}/cases/{ma}/messages", headers=HUY, json={"text": "x"}).status_code == 403
    assert client.post(f"{API}/cases/{ma}/escalate", headers=HA, json={"huong_dan_tiep_theo": "PEF 53%"}).status_code == 200
    r = client.post(f"{API}/cases/{ma}/messages", headers=HUY, json={"text": "Tôi là bác sĩ Huy, chị đến khám lại sáng mai."})
    assert r.status_code == 200 and r.json()["nguoi_gui"]["nhan"] == "Bác sĩ"
    # chờ bác sĩ: điều dưỡng không nhắn chen
    assert client.post(f"{API}/cases/{ma}/messages", headers=HA, json={"text": "x"}).status_code == 403
