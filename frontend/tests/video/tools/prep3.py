"""Chuẩn bị dữ liệu trước mỗi lần quay record3.spec.js (không quay). Chỉ chạy trên DB riêng cho video
(backend quay video: REBUILD_POSTGRES_DB=aftercare_video3, SCHEDULER_ENABLED=false, CORS cho cổng 5174).

0. Xoá bản PDF tải thử ở lần quay trước (khoá bắt đầu bằng video_).
1. Đặt lại dữ liệu demo (/demo/reset): Mai xanh 9 ngày, An vàng kéo dài -> đỏ, Hoa đỏ, Nam mất phản hồi.
2. Điều dưỡng Hà nhận và đóng ca khẩn cũ của ông An (từ check-in), để ca khẩn trong video là ca do An báo qua chat.
"""
import json
import os
import subprocess
import urllib.request

API = "http://localhost:8000/api/v1"
ADMIN, NURSE = "00000000-0000-0000-0000-000000000401", "00000000-0000-0000-0000-000000000201"
AN_EP = "00000000-0000-0000-0000-000000002001"


def call(method, path, token=None, body=None):
    req = urllib.request.Request(API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"content-type": "application/json", **({"authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=180) as r:
        raw = r.read()
        return json.loads(raw) if raw else None


def login(ma):
    return call("POST", "/auth/demo-login", body={"ma": ma})["access_token"]


at = login(ADMIN)
docs = call("GET", "/admin/knowledge/documents", at)
docs = docs if isinstance(docs, list) else docs.get("items", [])
for d in docs:
    if d["khoa_tai_lieu"].startswith("video_"):  # bản tải lên trong lần quay trước
        if d["trang_thai"] == "DA_DUYET":  # đang hiện thì phải ẩn trước mới xoá được
            call("PATCH", f"/admin/knowledge/documents/{d['ma']}", at, {"hien": False})
        call("DELETE", f"/admin/knowledge/documents/{d['ma']}", at)
        print("deleted upload", d["khoa_tai_lieu"])
out = call("POST", "/demo/reset", at)
print("reset", out["counts"])
nt = login(NURSE)
cases = call("GET", "/cases", nt)
cases = cases if isinstance(cases, list) else cases.get("items", cases)
for c in cases:
    if c.get("ma_dot") == AN_EP and c.get("trang_thai") == "CHO_NHAN" and not os.environ.get("KEEP_AN"):  # record4 quay chính ca này
        call("POST", f"/cases/{c.get('ma') or c['id']}/claim", nt)
        call("POST", f"/cases/{c.get('ma') or c['id']}/close", nt, {"ket_qua_dong": "Đã gọi điện, bệnh nhân xịt cắt cơn, dặn theo dõi sát và báo ngay khi nặng hơn."})
        print("closed An case", c.get('ma') or c['id'])
print("open:", [(c.get("ma_dot")[-4:], c.get("uu_tien"), c.get("loai_viec")) for c in call("GET", "/cases", nt) if c.get("trang_thai") == "CHO_NHAN"])

# Dọn phần /demo/reset không đụng tới (chỉ trên DB quay video): lịch tái khám, bệnh nhân Bình tạo ở cảnh xuất viện.
SQL = """
BEGIN;
UPDATE care_episodes SET tai_kham_luc = NULL, noi_tai_kham = NULL, ghi_chu_tai_kham = NULL;
DELETE FROM care_plans WHERE ma_dot IN (SELECT e.ma FROM care_episodes e JOIN patients p ON p.ma = e.ma_benh_nhan WHERE p.ma_benh_nhan = 'BN-2026-ASTHMA-06');
DELETE FROM care_episodes WHERE ma_benh_nhan IN (SELECT ma FROM patients WHERE ma_benh_nhan = 'BN-2026-ASTHMA-06');
DELETE FROM patients WHERE ma_benh_nhan = 'BN-2026-ASTHMA-06';
DELETE FROM users WHERE ten_dang_nhap = 'bn_binh';
COMMIT;
"""
r = subprocess.run(["docker", "exec", "-i", os.environ.get("PG_CONTAINER", "p052-postgres"), "psql", "-U", "postgres", "-d", os.environ.get("VIDEO_DB", "aftercare_video3"), "-v", "ON_ERROR_STOP=1"],
                   input=SQL, text=True, capture_output=True)
print("cleanup", r.returncode, r.stdout.strip().replace("\n", " "), r.stderr.strip()[:300])
