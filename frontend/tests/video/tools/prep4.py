"""Chuẩn bị cho record4.spec.js, chỉ trên DB quay video: chạy prep3 (đặt lại dữ liệu demo), rồi tạo nhắc nhở
của các mốc trong khoảng [tu, den] hôm nay theo giờ thật (mặc định 1 giờ 45 phút gần nhất).

    cd backend && REBUILD_POSTGRES_DB=aftercare_video3 python ../frontend/tests/video/tools/prep4.py [HH:MM HH:MM]
"""
import os
import runpy
import sys
from datetime import datetime, timedelta
from pathlib import Path

assert "video" in os.environ.get("REBUILD_POSTGRES_DB", ""), "Đặt REBUILD_POSTGRES_DB là DB quay video"
os.environ["KEEP_AN"] = "1"
P3 = runpy.run_path(str(Path(__file__).with_name("prep3.py")))
# Ông Nam không có trong kịch bản: đóng sẵn hồ sơ mất phản hồi để bảng điều dưỡng chỉ còn các ca được quay.
nt = P3["login"](P3["NURSE"])
for c in P3["call"]("GET", "/cases", nt):
    if c["loai_viec"] == "yeu_cau_lien_he" and c["trang_thai"] == "CHO_NHAN":
        P3["call"]("POST", f"/cases/{c['id']}/claim", nt)
        P3["call"]("POST", f"/cases/{c['id']}/close", nt, {"ket_qua_dong": "Đã liên hệ, bệnh nhân ổn."})
        print("closed Nam case", c["id"])
# Quay ngay sau nửa đêm thì /demo/reset chưa tạo check-in "sáng nay" của ông An (cần quá 00:30): gửi qua API như bệnh nhân,
# cùng số liệu với kịch bản demo. Mức ưu tiên do bộ quy tắc tự nâng (vàng kéo dài >= 24 giờ), không ghi tay.
if not any(c["ma_dot"] == P3["AN_EP"] and c["trang_thai"] == "CHO_NHAN" for c in P3["call"]("GET", "/cases", nt)):
    r = lambda v: {"trang_thai": "co_du_lieu", "gia_tri": v, "nguon": "benh_nhan_khai"}  # noqa: E731
    an = P3["login"]("00000000-0000-0000-0000-000000000101")
    today = f"{datetime.now():%Y-%m-%d}"
    out = P3["call"]("POST", f"/episodes/{P3['AN_EP']}/checkins", an, {
        "du_lieu": {"pef": r(200), "spo2": r(94), "thuc_giac_dem": r(True), "so_nhat_cat_con": r(2),
                    "hoat_dong": r("binh_thuong"), "kho_tho": r("khong")},
        "ngay_lich": today, "khoa_chong_trung": f"video:{today}", "thuoc": []})
    print("An check-in:", (out.get("screening") or {}).get("ket_qua"))
print("open:", [(c["ma_dot"][-4:], c["uu_tien"], c.get("ly_do_lam_sang")) for c in P3["call"]("GET", "/cases", nt) if c["trang_thai"] == "CHO_NHAN"])
# Giờ hệ thống cho cảnh nhắc thuốc: DEMO_AT="HH:MM" thì nhảy đồng hồ demo tới giờ đó hôm nay (W01 tự tạo nhắc);
# không đặt thì dùng giờ thật và tạo nhắc của khoảng [tu, den].
if os.environ.get("DEMO_AT"):
    from datetime import datetime as _dt
    at = P3["login"](P3["ADMIN"])
    P3["call"]("PUT", "/demo/clock", at, {"reset": True})
    print("clock", P3["call"]("PUT", "/demo/clock", at, {"at": f"{_dt.now():%Y-%m-%d}T{os.environ['DEMO_AT']}:00+07:00"}))
    sys.exit()
sys.path.insert(0, os.getcwd())
import src.main  # noqa: E402,F401  (nạp đủ model)
from src.core.db import get_db  # noqa: E402
from src.workers.demo_clock import TZ, _run_between  # noqa: E402

now = datetime.now(TZ)
start, end = now - timedelta(minutes=105), now
if len(sys.argv) == 3:
    start, end = (now.replace(hour=int(x[:2]), minute=int(x[3:]), second=0, microsecond=0) for x in sys.argv[1:])
for s in get_db():
    print("reminders", _run_between(s, start, end))
    s.commit()
