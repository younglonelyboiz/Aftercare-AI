"""W02 trên Postgres thật: thiếu N lần check-in liên tiếp -> mở hồ sơ yêu cầu liên hệ (BR-09), idempotent theo ngày."""
from __future__ import annotations

from datetime import date, timedelta

import pytest
from sqlalchemy import select, text

from src.modules.cases.models import CareCase
from src.modules.observation import service as obs_service
from src.modules.observation.schemas import CheckinIn
from src.workers import non_response
from tests.integration.conftest import DOT_MAI

pytestmark = pytest.mark.integration
TODAY = date(2026, 12, 6)


def _nr_cases(session, ma_dot=DOT_MAI):
    return session.scalars(select(CareCase).where(CareCase.ma_dot == ma_dot,
                                                  CareCase.loai_viec == "yeu_cau_lien_he")).all()


def _checkin(session, ctx, ngay, key):
    body = CheckinIn(du_lieu={"pef": {"trang_thai": "co_du_lieu", "gia_tri": 270, "nguon": "benh_nhan_khai"}},
                     ngay_lich=ngay, khoa_chong_trung=key)
    obs_service.submit_checkin(ctx, DOT_MAI, body, session)


def test_missing_checkins_open_contact_case_once(session):
    """Seed không có phiếu nào: Mai thiếu check-in nhiều ngày -> một hồ sơ yeu_cau_lien_he mức THUONG."""
    created = non_response.run(session, today=TODAY)
    session.commit()
    assert created >= 1
    cases = _nr_cases(session)
    assert len(cases) == 1
    c = cases[0]
    assert c.uu_tien == "THUONG" and c.trang_thai == "CHO_NHAN"
    assert c.khoa_chuyen_ho_tro == f"nr:{DOT_MAI}:{TODAY}"
    ev = session.execute(text("select loai_tac_nhan, ly_do from care_events where ma_ho_so=:m and loai_su_kien='MO_HO_SO'"),
                         {"m": c.ma}).one()
    assert ev.loai_tac_nhan == "he_thong" and "Thiếu check-in" in ev.ly_do   # nhật ký: hệ thống mở, kèm lý do
    assert non_response.run(session, today=TODAY) == 0     # chạy lại cùng ngày: không tạo trùng
    session.commit()
    assert len(_nr_cases(session)) == 1


def test_recent_checkin_prevents_case(session, ctx_mai):
    """Có phiếu ở ngày check-in gần nhất theo lịch -> không mở hồ sơ cho Mai."""
    _checkin(session, ctx_mai, TODAY - timedelta(days=1), "nr-1")
    session.commit()
    non_response.run(session, today=TODAY)
    session.commit()
    assert _nr_cases(session) == []
