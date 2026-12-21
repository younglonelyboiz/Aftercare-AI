"""Đặt lại dữ liệu demo (chỉ khi DEMO_MODE): xoá dữ liệu phát sinh, nạp lại tài khoản/đợt/kế hoạch từ seed,
rồi tạo sẵn lịch sử 9 ngày cho từng bệnh nhân theo kịch bản trình diễn.

Lịch sử được tạo qua đúng service thật (observation.submit_checkin, tick_medication -> screening -> cases),
sau đó lùi mốc thời gian về ngày tương ứng. Vì vậy vùng, hồ sơ và nhắc nhở khớp với bộ quy tắc hiện hành.

Trạng thái sau khi đặt lại (ngày = hôm nay theo giờ Việt Nam):
- Trần Thị Mai, Lê Hoàng Long: 9 ngày vùng xanh tới hôm qua, hôm nay chưa check-in (để check-in trực tiếp khi demo).
  Long thiếu check-in 3 ngày trước (để hỏi trợ lý "tôi có bỏ check-in không").
- Nguyễn Văn An: xanh, rồi vàng sáng hôm qua (điều dưỡng Hà đã gọi và đóng hồ sơ) và vẫn vàng sáng nay
  -> vùng vàng kéo dài >= 24 giờ, bộ quy tắc nâng lên ĐỎ, hồ sơ KHẨN chờ nhận.
- Đỗ Thị Hoa (thêm mới): xanh tới hôm qua, sáng nay PEF < 60% và SpO2 89% -> vùng đỏ, hồ sơ KHẨN chờ nhận.
- Vũ Đức Nam (thêm mới): bỏ check-in 3 ngày gần nhất -> hồ sơ yêu cầu liên hệ (W02).
Không đụng kho tri thức (medical_knowledge_chunks, knowledge_documents) và cache câu hỏi.
"""
from __future__ import annotations

import copy
import json
import os
import random
from datetime import date, datetime, time, timedelta
from pathlib import Path
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.orm import Session

from src.core.security import AuthContext, hash_password

SEED = Path(__file__).resolve().parents[3] / "Data" / "seeds" / "rebuild_seed.json"
HISTORY_DAYS = 9
# Bảng dữ liệu phát sinh khi dùng hệ thống; TRUNCATE cùng lúc vì care_cases <-> chat_messages tham chiếu vòng.
RUNTIME_TABLES = ("notifications", "ai_summaries", "care_events", "care_cases", "screening_results",
                  "medication_logs", "observations", "chat_messages", "chat_conversations")

U = lambda n: UUID(f"00000000-0000-0000-0000-{n:012d}")  # noqa: E731
AN, MAI, LONG, HOA, NAM = "an", "mai", "long", "hoa", "nam"
PATIENTS = {  # khóa kịch bản -> (user, patient, đợt)
    AN: (U(101), U(1001), U(2001)),
    MAI: (U(102), U(1002), U(2002)),
    LONG: (U(103), U(1003), U(2003)),
    HOA: (U(104), U(1004), U(2004)),
    NAM: (U(105), U(1005), U(2005)),
}


def _extra_rows(seed: dict) -> dict:
    """Hai bệnh nhân demo bổ sung, kế hoạch dựng từ kế hoạch của bà Mai (thuốc theo lịch + cắt cơn)."""
    mai_plan = next(p for p in seed["care_plans"] if p["ma_dot"] == str(U(2002)))
    rows = {"users": [], "patients": [], "care_episodes": [], "care_plans": []}
    for key, name, login, code, doctor, pef, start in (
        (HOA, "Đỗ Thị Hoa", "bn_hoa", "BN-2026-ASTHMA-04", U(301), 300, "2026-10-20"),
        (NAM, "Vũ Đức Nam", "bn_nam", "BN-2026-ASTHMA-05", U(302), 350, "2026-11-02"),
    ):
        user, patient, dot = PATIENTS[key]
        n = int(str(dot)[-1])
        rows["users"].append({"ma": str(user), "ten_dang_nhap": login, "ten_hien_thi": name, "vai_tro": "benh_nhan",
                              "mat_khau_bam": "TODO(hash)", "quyen_bo_sung": [], "dang_hoat_dong": True})
        rows["patients"].append({"ma": str(patient), "ma_tai_khoan": str(user), "ma_benh_nhan": code, "ho_ten": name})
        rows["care_episodes"].append({
            "ma": str(dot), "ma_benh_nhan": str(patient), "ma_bac_si_phu_trach": str(doctor), "nguoi_tao": str(doctor),
            "ly_do_bat_dau": "SAU_XUAT_VIEN", "trang_thai": "dang_theo_doi", "bat_dau_luc": f"{start}T00:00:00Z"})
        nd = copy.deepcopy(mai_plan["noi_dung"])
        nd["chi_so_nen"] = {**nd["chi_so_nen"], "pef": pef, "xac_nhan_luc": f"{start}T00:00:00Z"}
        for m in nd["thuoc"]:
            if m.get("tu_ngay"):
                m["tu_ngay"] = start
        lo, hi = round(pef * 0.6), round(pef * 0.8)
        nd["huong_dan_hanh_dong"] = {
            "xanh": f"PEF >= {hi} (>=80%). Tiếp tục duy trì Symbicort 160/4.5mcg 2 nhát x 2 lần/ngày.",
            "vang": f"PEF {lo} - {hi - 1} (60-80%). Xịt ngay 2 nhát Ventolin 100mcg qua buồng đệm, nghỉ ngơi và đo lại sau 20 phút.",
            "do": f"PEF < {lo} (<60%) hoặc khó thở nhiều. Xịt ngay 2-4 nhát Ventolin và gọi 115."}
        rows["care_plans"].append({**mai_plan, "ma": str(U(3000 + n)), "ma_dot": str(dot), "noi_dung": nd,
                                   "nguoi_tao": str(doctor), "bac_si_duyet": str(doctor),
                                   "duyet_luc": f"{start}T01:00:00Z", "ly_do_thay_doi": "Bệnh nhân demo bổ sung."})
    return rows


def _load_rows() -> dict:
    seed = json.loads(SEED.read_text(encoding="utf-8"))
    extra = _extra_rows(seed)
    return {k: seed.get(k, []) + extra[k] for k in ("users", "patients", "care_episodes", "care_plans")}


def _restore_accounts(s: Session, rows: dict) -> None:
    """Xoá tài khoản/đợt/kế hoạch tạo thêm khi demo (vd. bệnh nhân xuất viện trực tiếp), nạp lại bản seed."""
    from scripts.seed_rebuild import _coerce
    from src.modules.care.models import CareEpisode, CarePlan
    from src.modules.identity.models import Patient, User

    keep = {k: [r["ma"] for r in v] for k, v in rows.items()}
    s.execute(text("DELETE FROM care_plans WHERE NOT (ma::text = ANY(:k))"), {"k": keep["care_plans"]})
    s.execute(text("DELETE FROM care_episodes WHERE NOT (ma::text = ANY(:k))"), {"k": keep["care_episodes"]})
    s.execute(text("DELETE FROM patients WHERE NOT (ma::text = ANY(:k))"), {"k": keep["patients"]})
    # Tài khoản đã duyệt tài liệu tri thức thì giữ (không đụng kho tri thức).
    s.execute(text("DELETE FROM users WHERE NOT (ma::text = ANY(:k)) "
                   "AND ma NOT IN (SELECT nguoi_duyet FROM knowledge_documents WHERE nguoi_duyet IS NOT NULL)"),
              {"k": keep["users"]})
    pw = hash_password(os.environ.get("SEED_PASSWORD", "Demo@123"))
    for key, model in (("users", User), ("patients", Patient), ("care_episodes", CareEpisode), ("care_plans", CarePlan)):
        for row in rows[key]:
            if key == "users" and row.get("mat_khau_bam") == "TODO(hash)":
                row = {**row, "mat_khau_bam": pw}
            s.merge(model(**_coerce(model, row)))
        s.flush()


# ---------- lịch sử ----------

def _r(value):
    return {"trang_thai": "co_du_lieu", "gia_tri": value, "nguon": "benh_nhan_khai"}


def _form(pef=None, spo2=None, *, night=False, puffs=0, limited=False, dyspnea="khong") -> dict:
    d = {"thuc_giac_dem": _r(night), "hoat_dong": _r("han_che_mot_phan" if limited else "binh_thuong"),
         "kho_tho": _r(dyspnea), "so_nhat_cat_con": _r(puffs)}
    d["pef"] = _r(pef) if pef is not None else {"trang_thai": "chua_do"}
    d["spo2"] = _r(spo2) if spo2 is not None else {"trang_thai": "chua_do"}
    return d


def _at(day: date, hh: int, mm: int, tz) -> datetime:
    return datetime.combine(day, time(hh, mm), tzinfo=tz)


def _backdate(s: Session, obs_id: UUID, when: datetime) -> None:
    """Lùi mốc của phiếu, kết quả sàng lọc, hồ sơ mở từ nó và các sự kiện/thông báo của hồ sơ đó."""
    p = {"o": obs_id, "t": when}
    s.execute(text("UPDATE observations SET tao_luc = :t, quan_sat_luc = :t WHERE ma = :o"), p)
    s.execute(text("UPDATE screening_results SET tao_luc = :t + interval '2 second' WHERE ma_observation = :o"), p)
    cases = "SELECT c.ma FROM care_cases c JOIN screening_results r ON r.ma = c.ma_sang_loc WHERE r.ma_observation = :o"
    s.execute(text(f"UPDATE care_cases SET tao_luc = :t + interval '3 second' WHERE ma IN ({cases})"), p)
    s.execute(text(f"UPDATE care_events SET xay_ra_luc = :t + interval '3 second' WHERE ma_ho_so IN ({cases})"), p)
    s.execute(text(f"UPDATE notifications SET tao_luc = :t + interval '3 second', du_kien_gui = :t + interval '3 second' "
                   f"WHERE ma_ho_so IN ({cases})"), p)
    s.execute(text("UPDATE medication_logs SET tao_luc = dung_thuc_te_luc WHERE ma_observation = :o"), p)


def _plan_doses(plan: dict, day: date) -> list[tuple[str, str]]:
    from src.modules.care import schedule
    return list(schedule.medication_slots(plan["noi_dung"], day))


def _checkin(s: Session, key: str, day: date, form: dict, when: datetime, rng: random.Random,
             miss_rate: float = 0.1, note: str | None = None) -> str:
    """Một lần check-in kèm tick các liều theo lịch đến trước giờ check-in; liều sau đó tick riêng. Trả kết quả sàng lọc."""
    from src.modules.care import service as care_service
    from src.modules.observation import service as obs_service
    from src.modules.observation.schemas import CheckinIn, MedicationTickIn

    user, patient, dot = PATIENTS[key]
    ctx = AuthContext(user_id=user, role="benh_nhan", patient_id=patient, ma_dot=dot)
    plan = care_service.get_active_plan_internal(s, dot)
    ticks, later = [], []
    for med_key, gio in _plan_doses(plan, day):
        if rng.random() < miss_rate:
            continue
        hh, mm = map(int, gio.split(":"))
        taken = _at(day, hh, mm, when.tzinfo) + timedelta(minutes=rng.randint(0, 25))
        t = MedicationTickIn(med_key=med_key, ngay_du_kien=day, gio_du_kien=gio, dung_thuc_te_luc=taken)
        (ticks if taken <= when else later).append(t)
    puffs = (form.get("so_nhat_cat_con") or {}).get("gia_tri") or 0
    if puffs:
        reliever = next((m["med_key"] for m in plan["noi_dung"]["thuoc"] if m["cach_dung"] == "khi_can"), None)
        if reliever:
            ticks.append(MedicationTickIn(med_key=reliever, dung_thuc_te_luc=when - timedelta(minutes=40)))
    out = obs_service.submit_checkin(ctx, dot, CheckinIn(
        du_lieu=form, ngay_lich=day, khoa_chong_trung=f"demo:{dot}:{day}", thuoc=ticks, loi_ke_goc=note), s)
    _backdate(s, out["ma_observation"], when)
    for t in later:
        obs_service.tick_medication(ctx, dot, t, s)
    s.execute(text("UPDATE medication_logs SET tao_luc = dung_thuc_te_luc WHERE ma_dot = :d AND tao_luc > dung_thuc_te_luc"),
              {"d": dot})
    return (out.get("screening") or {}).get("ket_qua")


def _ticks_only(s: Session, key: str, day: date, rng: random.Random, until: datetime) -> None:
    """Ngày không check-in vẫn có thể đã dùng thuốc (thiếu tick thuốc không tính là mất phản hồi)."""
    from src.modules.care import service as care_service
    from src.modules.observation import service as obs_service
    from src.modules.observation.schemas import MedicationTickIn

    user, patient, dot = PATIENTS[key]
    ctx = AuthContext(user_id=user, role="benh_nhan", patient_id=patient, ma_dot=dot)
    plan = care_service.get_active_plan_internal(s, dot)
    for med_key, gio in _plan_doses(plan, day):
        hh, mm = map(int, gio.split(":"))
        taken = _at(day, hh, mm, until.tzinfo) + timedelta(minutes=rng.randint(0, 25))
        if taken <= until and rng.random() > 0.15:
            obs_service.tick_medication(ctx, dot, MedicationTickIn(med_key=med_key, ngay_du_kien=day, gio_du_kien=gio,
                                                                   dung_thuc_te_luc=taken), s)
    s.execute(text("UPDATE medication_logs SET tao_luc = dung_thuc_te_luc WHERE ma_dot = :d AND tao_luc > dung_thuc_te_luc"),
              {"d": dot})


def _green(rng: random.Random, pef_base: int | None) -> dict:
    pef = round(pef_base * rng.uniform(0.84, 0.97) / 5) * 5 if pef_base else None
    d = _form(pef, rng.choice([96, 97, 97, 98]))
    if not pef_base:  # không có PEF nền: cần đủ bộ triệu chứng hôm nay thì mới xếp XANH được
        d.update({k: _r(False) for k in ("ho", "kho_khe", "tuc_nguc", "trieu_chung_sang")})
    return d


def _close_handled(s: Session, key: str, ket_qua: str, at: datetime) -> None:
    """Điều dưỡng Hà đã nhận và đóng các hồ sơ đang mở của bệnh nhân (dùng cho hồ sơ của những ngày trước)."""
    from src.modules.cases import service as cases_service
    nurse = AuthContext(user_id=U(201), role="dieu_duong")
    dot = PATIENTS[key][2]
    ids = s.execute(text("SELECT ma FROM care_cases WHERE ma_dot = :d AND trang_thai = 'CHO_NHAN'"), {"d": dot}).scalars()
    for ma in list(ids):
        cases_service.claim_case(nurse, ma, s)
        cases_service.close_case(nurse, ma, ket_qua, s)
        p = {"m": ma, "t": at}
        s.execute(text("UPDATE care_cases SET nhan_luc = :t, dong_luc = :t + interval '25 minute' WHERE ma = :m"), p)
        s.execute(text("UPDATE care_events SET xay_ra_luc = :t + (CASE loai_su_kien WHEN 'DONG_HO_SO' "
                       "THEN interval '25 minute' ELSE interval '0 minute' END) "
                       "WHERE ma_ho_so = :m AND loai_su_kien IN ('NHAN_VIEC', 'DONG_HO_SO')"), p)


def build_history(s: Session, now: datetime) -> dict:
    """Tạo lịch sử theo kịch bản; trả {bệnh nhân: [kết quả sàng lọc theo thứ tự]}."""
    from src.workers import non_response

    tz, today = now.tzinfo, now.date()
    rng = random.Random(20261221)
    days = [today - timedelta(days=i) for i in range(HISTORY_DAYS, 0, -1)]  # 9 ngày, tới hôm qua
    evening = lambda d: _at(d, 19, rng.randint(2, 40), tz)  # noqa: E731  (giờ check-in theo kế hoạch: 19:00)
    out: dict[str, list] = {k: [] for k in PATIENTS}

    for key, base in ((MAI, 280), (LONG, 400)):
        for d in days:
            if key == LONG and d == today - timedelta(days=3):
                _ticks_only(s, key, d, rng, evening(d))
                continue
            out[key].append(_checkin(s, key, d, _green(rng, base), evening(d), rng))

    # Ông An: kế hoạch chưa có PEF nền (đo SpO2 + triệu chứng). Vàng từ hôm qua, sáng nay vẫn vàng -> R09.
    # Mốc vàng hôm qua cách lúc đặt lại ~26 giờ (sàng lọc tính R09 theo giờ thật), nhưng vẫn thuộc ngày hôm qua.
    an_yellow = max(min(now - timedelta(hours=26), _at(days[-1], 6, 30, tz)), _at(days[-1], 0, 5, tz))
    for d in days[:-1]:
        out[AN].append(_checkin(s, AN, d, _green(rng, None), evening(d), rng))
    out[AN].append(_checkin(s, AN, days[-1], _form(None, 94, night=True, puffs=2), an_yellow, rng,
                            note="Đêm qua thức giấc 2 lần vì ho và khò khè."))
    _close_handled(s, AN, "Đã gọi điện: bệnh nhân xịt 2 nhát cắt cơn, đỡ khò khè. Dặn đo lại và check-in sáng mai.",
                   an_yellow + timedelta(minutes=30))
    am = min(now - timedelta(minutes=30), _at(today, 8, 10, tz))
    if am.date() == today:
        out[AN].append(_checkin(s, AN, today, _form(200, 94, night=True, puffs=2), am, rng))

    # Bà Hoa: xanh tới hôm qua, sáng nay đỏ.
    for d in days:
        out[HOA].append(_checkin(s, HOA, d, _green(rng, 300), evening(d), rng))
    red_at = min(now - timedelta(minutes=10), _at(today, 9, 5, tz))
    if red_at.date() == today:
        out[HOA].append(_checkin(s, HOA, today, _form(160, 89, night=True, puffs=4, limited=True, dyspnea="khi_nghi"),
                                 red_at, rng, note="Khó thở cả khi ngồi nghỉ, xịt 4 nhát Ventolin chỉ đỡ một chút."))

    # Ông Nam: đều đặn tới 4 ngày trước, rồi mất phản hồi 3 ngày gần nhất.
    for d in days[:-3]:
        out[NAM].append(_checkin(s, NAM, d, _green(rng, 350), evening(d), rng, miss_rate=0.25))
    non_response.run(s, today=today)
    return out


def reset(s: Session, now: datetime) -> dict:
    """Xoá dữ liệu phát sinh, nạp lại seed + bệnh nhân demo, tạo lịch sử. Gọi trong một giao dịch."""
    s.execute(text(f"TRUNCATE {', '.join(RUNTIME_TABLES)}"))
    _restore_accounts(s, _load_rows())
    history = build_history(s, now)
    s.flush()
    counts = {t: s.execute(text(f"SELECT count(*) FROM {t}")).scalar() for t in
              ("observations", "medication_logs", "care_cases", "notifications")}
    return {"history": history, "counts": counts}
