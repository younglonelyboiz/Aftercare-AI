"""SQL thật cho care / observation / screening / cases."""
from __future__ import annotations

from datetime import date, datetime, timezone

import pytest
from sqlalchemy import select, text

from src.core.errors import Conflict, Forbidden
from src.modules.care import service as care_service
from src.modules.cases import service as cases_service
from src.modules.cases.models import CareCase
from src.modules.observation import service as obs_service
from src.modules.observation.schemas import CheckinIn, MedicationTickIn, SymptomIn
from tests.integration.conftest import DOT_AN, DOT_MAI, make_ctx

pytestmark = pytest.mark.integration


def rd(v, nguon="benh_nhan_khai"):
    return {"trang_thai": "co_du_lieu", "gia_tri": v, "nguon": nguon}


# ---------------- care ----------------
def test_get_active_plan_own_episode(session, ctx_mai):
    plan = care_service.get_active_plan(ctx_mai, DOT_MAI, session)
    assert plan["trang_thai"] == "da_duyet" and plan["phien_ban"] == 1
    assert plan["noi_dung"]["chi_so_nen"]["pef"] == 280


def test_get_active_plan_forbidden_for_other_patient(session, ctx_an):
    with pytest.raises(Forbidden):
        care_service.get_active_plan(ctx_an, DOT_MAI, session)


# ---------------- observation + screening ----------------
def _screen_row(session, ma_obs):
    return session.execute(text("select ket_qua, rule_version from screening_results where ma_observation=:m"),
                           {"m": ma_obs}).one()


def test_checkin_do_opens_case(session, ctx_mai):
    body = CheckinIn(du_lieu={"pef": rd(150)}, ngay_lich=date(2026, 12, 1), khoa_chong_trung="ck-1")
    out = obs_service.submit_checkin(ctx_mai, DOT_MAI, body, session)
    assert out["created"] and out["screening"]["ket_qua"] == "DO"   # 150/280 = 53% < 60%
    assert _screen_row(session, out["ma_observation"]).ket_qua == "DO"
    case = session.scalar(select(CareCase).where(CareCase.khoa_chuyen_ho_tro == f"screen:{out['screening']['id']}"))
    assert case is not None and case.uu_tien == "KHAN" and case.loai_viec == "canh_bao"
    assert case.trang_thai == "CHO_NHAN" and case.ma_sang_loc == out["screening"]["id"]


def test_checkin_idempotent_and_conflict(session, ctx_mai):
    body = CheckinIn(du_lieu={"pef": rd(150)}, ngay_lich=date(2026, 12, 1), khoa_chong_trung="ck-1")
    a = obs_service.submit_checkin(ctx_mai, DOT_MAI, body, session)
    b = obs_service.submit_checkin(ctx_mai, DOT_MAI, body, session)
    assert a["ma_observation"] == b["ma_observation"] and b["created"] is False
    assert session.scalar(text("select count(*) from care_cases")) == 1
    other = CheckinIn(du_lieu={"pef": rd(300)}, ngay_lich=date(2026, 12, 1), khoa_chong_trung="ck-1")
    with pytest.raises(Conflict):
        obs_service.submit_checkin(ctx_mai, DOT_MAI, other, session)


def test_checkin_vang_opens_case_cao(session, ctx_mai):
    # PEF 200/280 = 71% (60-80%) -> VANG
    body = CheckinIn(du_lieu={"pef": rd(200)}, ngay_lich=date(2026, 12, 2), khoa_chong_trung="ck-v")
    out = obs_service.submit_checkin(ctx_mai, DOT_MAI, body, session)
    assert out["screening"]["ket_qua"] == "VANG"
    case = session.scalar(select(CareCase).where(CareCase.ma_dot == DOT_MAI))
    assert case.uu_tien == "CAO"


def test_checkin_xanh_no_case(session, ctx_mai):
    body = CheckinIn(du_lieu={"pef": rd(280), "spo2": rd(98)}, ngay_lich=date(2026, 12, 2), khoa_chong_trung="ck-x")
    out = obs_service.submit_checkin(ctx_mai, DOT_MAI, body, session)
    assert out["screening"]["ket_qua"] == "XANH"
    assert session.scalar(text("select count(*) from care_cases")) == 0


def test_baseline_null_pef_only_is_chua_du_du_lieu(session, ctx_an):
    # An: chi_so_nen.pef = null -> không tính được pef_pct; chỉ có PEF thì không đủ nhóm dữ liệu
    body = CheckinIn(du_lieu={"pef": rd(150)}, ngay_lich=date(2026, 12, 2), khoa_chong_trung="an-1")
    out = obs_service.submit_checkin(ctx_an, DOT_AN, body, session)
    assert out["screening"]["ket_qua"] == "CHUA_DU_DU_LIEU"
    assert session.scalar(text("select count(*) from care_cases")) == 0


def test_baseline_null_but_danger_sign_is_do(session, ctx_an):
    # worst-case: một quy tắc DO là đủ, dù thiếu chỉ số nền
    body = SymptomIn(du_lieu={"tim_moi": rd(True)}, khoa_chong_trung="an-sym")
    out = obs_service.submit_symptom(ctx_an, DOT_AN, body, session)
    assert out["screening"]["ket_qua"] == "DO"
    assert session.scalar(text("select count(*) from care_cases where uu_tien='KHAN'")) == 1


def test_submit_from_chat_do_opens_case(session, ctx_mai):
    out = obs_service.submit_from_chat(ctx_mai, {"kho_tho": "kho_noi_kho_di", "ho": True}, "tôi khó nói", session)
    assert out["nguon"] == "chat" and out["loai"] == "symptom"
    assert out["du_lieu"]["kho_tho"]["nguon"] == "ai_trich_xuat"
    assert out["screening"]["ket_qua"] == "DO"
    key = f"screen:{out['screening']['id']}"
    assert session.scalar(select(CareCase.ma).where(CareCase.khoa_chuyen_ho_tro == key)) is not None


def test_submit_from_chat_vang_and_missing_none(session, ctx_mai):
    out = obs_service.submit_from_chat(ctx_mai, {"ho": True, "pef": None}, "tôi ho", session)
    assert out["screening"]["ket_qua"] == "VANG"
    assert out["du_lieu"]["pef"] == {"trang_thai": "chua_tra_loi"}


def test_submit_from_chat_baseline_null_not_enough(session, ctx_an):
    out = obs_service.submit_from_chat(ctx_an, {"pef": 150}, "pef 150", session)
    assert out["screening"]["ket_qua"] == "CHUA_DU_DU_LIEU"


def test_medication_logs_filter_by_date(session, ctx_mai):
    plan_ck = CheckinIn(
        du_lieu={"pef": rd(280)}, ngay_lich=date(2026, 12, 1), khoa_chong_trung="ck-m",
        thuoc=[MedicationTickIn(med_key="symbicort", ngay_du_kien=date(2026, 12, 1), gio_du_kien="08:00")])
    obs_service.submit_checkin(ctx_mai, DOT_MAI, plan_ck, session)
    obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
        med_key="symbicort", ngay_du_kien=date(2026, 12, 2), gio_du_kien="20:00"), session)
    obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
        med_key="ventolin", dung_thuc_te_luc=datetime(2026, 12, 2, 5, tzinfo=timezone.utc)), session)
    all_logs = obs_service.list_medication_logs(ctx_mai, DOT_MAI, session=session)
    assert len(all_logs) == 3
    d1 = obs_service.list_medication_logs(ctx_mai, DOT_MAI, date(2026, 12, 1), session)
    assert [(x["med_key"], x["gio_du_kien"]) for x in d1] == [("symbicort", "08:00")]
    d2 = obs_service.list_medication_logs(ctx_mai, DOT_MAI, date(2026, 12, 2), session)
    assert [x["med_key"] for x in d2] == ["symbicort"]
    # tick lặp cùng lần dùng -> không tạo thêm
    obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
        med_key="symbicort", ngay_du_kien=date(2026, 12, 2), gio_du_kien="20:00"), session)
    assert len(obs_service.list_medication_logs(ctx_mai, DOT_MAI, session=session)) == 3


# ---------------- cases ----------------
def _open(session, ctx, loai, uu_tien, why):
    return cases_service.open_case(ctx, loai, uu_tien, why, session)


def test_list_open_cases_ordering(session, ctx_mai, nurse_ha):
    thuong = _open(session, ctx_mai, "yeu_cau_lien_he", "THUONG", "a")
    khan = _open(session, ctx_mai, "canh_bao", "KHAN", "b")
    cao = _open(session, ctx_mai, "canh_bao", "CAO", "c")
    ids = [c["id"] for c in cases_service.list_open_cases(nurse_ha, session)]
    assert ids == [khan["id"], cao["id"], thuong["id"]]


def test_open_case_idempotent(session, ctx_mai):
    a = _open(session, ctx_mai, "canh_bao", "CAO", "same")
    b = _open(session, ctx_mai, "canh_bao", "CAO", "same")
    assert a["id"] == b["id"] and a["created"] and not b["created"]


def test_claim_atomic_and_close(session, ctx_mai, nurse_ha, nurse_tuan):
    c = _open(session, ctx_mai, "canh_bao", "KHAN", "x")
    got = cases_service.claim_case(nurse_ha, c["id"], session)
    assert got["trang_thai"] == "DANG_XU_LY" and got["nguoi_xu_ly_id"] == nurse_ha.user_id
    with pytest.raises(Conflict):
        cases_service.claim_case(nurse_tuan, c["id"], session)
    with pytest.raises(Forbidden):
        cases_service.close_case(nurse_tuan, c["id"], "xong", session)
    done = cases_service.close_case(nurse_ha, c["id"], "đã gọi bệnh nhân", session)
    assert done["trang_thai"] == "HOAN_TAT" and done["ket_qua_dong"]
    assert cases_service.list_open_cases(nurse_ha, session) == []
    n = session.scalar(text("select count(*) from care_events where ma_ho_so=:m"), {"m": c["id"]})
    assert n == 3   # MO_HO_SO, NHAN_VIEC, DONG_HO_SO


def test_claim_two_concurrent_sessions_one_wins(ctx_mai, nurse_ha, nurse_tuan):
    """Hai session/giao dịch thật: UPDATE có điều kiện chỉ để một bên thắng."""
    from src.core.db import get_session_factory
    f = get_session_factory()
    with f() as s0:
        c = _open(s0, ctx_mai, "canh_bao", "KHAN", "race")
        s0.commit()
    s1, s2 = f(), f()
    try:
        assert cases_service.repo.claim(s1, c["id"], nurse_ha.user_id, datetime.now(timezone.utc)) is True
        # s2 chạy khi s1 chưa commit sẽ chờ khóa dòng; commit s1 trước rồi s2 mới thấy trạng thái mới
        s1.commit()
        assert cases_service.repo.claim(s2, c["id"], nurse_tuan.user_id, datetime.now(timezone.utc)) is False
        s2.commit()
    finally:
        s1.close()
        s2.close()
    with f() as s3:
        assert s3.get(CareCase, c["id"]).nguoi_xu_ly_id == nurse_ha.user_id


def test_tick_rejected_outside_medication_dates(session, ctx_mai):
    """Symbicort của Mai bắt đầu 15/09/2026: ghi liều trước ngày đó bị từ chối; Montelukast (thuốc uống) ghi được."""
    from src.modules.observation.service import Invalid
    with pytest.raises(Invalid):
        obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
            med_key="symbicort", ngay_du_kien=date(2026, 9, 14), gio_du_kien="08:00"), session)
    out = obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
        med_key="montelukast", ngay_du_kien=date(2026, 12, 1), gio_du_kien="21:00"), session)
    assert out["med_key"] == "montelukast"


def test_medication_logs_khoang_ngay_gom_ca_thuoc_khi_can(session, ctx_mai):
    """from/to lọc log theo lịch bằng ngay_du_kien; thuốc khi cần (không có lịch) theo ngày giờ Việt Nam lúc dùng."""
    for d in (1, 2, 3):
        obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
            med_key="symbicort", ngay_du_kien=date(2026, 12, d), gio_du_kien="08:00"), session)
    # 18:00 UTC ngày 02/12 = 01:00 ngày 03/12 giờ Việt Nam
    obs_service.tick_medication(ctx_mai, DOT_MAI, MedicationTickIn(
        med_key="ventolin", dung_thuc_te_luc=datetime(2026, 12, 2, 18, tzinfo=timezone.utc)), session)
    r = obs_service.list_medication_logs(ctx_mai, DOT_MAI, session=session,
                                         tu_ngay=date(2026, 12, 2), den_ngay=date(2026, 12, 2))
    assert [x["med_key"] for x in r] == ["symbicort"]
    r = obs_service.list_medication_logs(ctx_mai, DOT_MAI, session=session,
                                         tu_ngay=date(2026, 12, 3), den_ngay=date(2026, 12, 3))
    assert sorted(x["med_key"] for x in r) == ["symbicort", "ventolin"]
    r = obs_service.list_medication_logs(ctx_mai, DOT_MAI, session=session, tu_ngay=date(2026, 12, 2))
    assert len(r) == 3
