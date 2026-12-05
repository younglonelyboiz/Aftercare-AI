"""Luật OUT-GROUNDING: nhận nguyên văn cả câu hoặc trọn vế (sau ":" / ";"), bỏ ký hiệu markdown;
không nhận khi phần bị bỏ mang phủ định hoặc điều kiện, không nhận cắt giữa vế."""
from src.modules.assistant.guards.claim_grounding import is_extractively_grounded


def ok(answer, *contents):
    return is_extractively_grounded(answer, [{"content": c, "citation": "CHK-1"} for c in contents])


def test_cau_nguyen_van_qua():
    assert ok("Run tay thường gặp khi dùng SABA lần đầu.", "Run tay thường gặp khi dùng SABA lần đầu.")


def test_bo_nhan_dau_cau_qua():
    src = "Tác dụng phụ: run và nhịp tim nhanh thường được báo cáo khi sử dụng SABA lần đầu."
    assert ok("Run và nhịp tim nhanh thường được báo cáo khi sử dụng SABA lần đầu.", src)


def test_markdown_tieu_de_va_bang_qua():
    assert ok("Nhắc nhở người bị hen tiêm phòng cúm.", "## Nhắc nhở người bị hen tiêm phòng cúm")
    assert ok("Triệu chứng ban ngày hơn hai lần/tuần.", "| Triệu chứng ban ngày hơn hai lần/tuần | Có |")


def test_tron_ve_sau_dau_cham_phay_qua():
    src = "Tăng tuân thủ: giải thích bản chất của hen là bệnh mạn tính; dùng thuốc kiểm soát hen đều đặn mỗi ngày."
    assert ok("Dùng thuốc kiểm soát hen đều đặn mỗi ngày.", src)


def test_bo_phan_chong_chi_dinh_bi_chan():
    assert not ok("Dùng thuốc chẹn beta không chọn lọc cho người bệnh.",
                  "Chống chỉ định: dùng thuốc chẹn beta không chọn lọc cho người bệnh.")


def test_bo_dieu_kien_bi_chan():
    assert not ok("Tăng gấp đôi liều thuốc kiểm soát hen ngay.",
                  "Nếu PEF dưới 60% trị số tốt nhất: tăng gấp đôi liều thuốc kiểm soát hen ngay.")


def test_cat_giua_ve_bi_chan():
    assert not ok("PEF dưới 60% trị số tốt nhất.",
                  "Tăng thuốc kiểm soát nếu PEF dưới 60% trị số tốt nhất hoặc không cải thiện sau 48 giờ.")


def test_ve_qua_ngan_bi_chan():
    assert not ok("Có.", "Tiêm phòng cúm: có.")


def test_dien_dat_lai_bi_chan():
    assert not ok("SABA có thể làm run tay lúc mới dùng.", "Tác dụng phụ: run tay thường gặp khi dùng SABA lần đầu.")
