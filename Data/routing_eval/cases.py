"""Bộ câu thử định tuyến TEMPLATE / PLAN / ACTION / ANSWER.

DỮ LIỆU TỔNG HỢP: câu seed lấy từ docs/DANH_SACH_CAU_CACHE.md và Data/cache_benchmark_v2/seed_pool.jsonl;
câu test do Claude viết tay, nhãn gán theo cách xây dựng (không phải dữ liệu bệnh nhân thật).
Câu test KHÔNG trùng nguyên văn câu seed (để đo L2, không đo L1).
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

# ---------- seed: (loại, nhãn, [câu]) ----------
SEEDS = [
    ("TEMPLATE", "doi_chieu_thuoc_hom_nay", ["Hôm nay tôi đã uống thuốc đủ chưa?", "Hôm nay tôi uống thuốc đủ chưa",
                                             "Tôi đã uống hết thuốc hôm nay chưa"]),
    ("TEMPLATE", "thuoc_con_thieu_hom_nay", ["Hôm nay tôi còn thiếu liều thuốc nào?", "Còn thuốc nào hôm nay tôi chưa uống",
                                             "Liều nào hôm nay tôi chưa dùng"]),
    ("TEMPLATE", "danh_sach_thuoc_ke_hoach", ["Tôi đang được kê những thuốc gì?", "Đơn thuốc của tôi gồm những gì",
                                              "Tôi phải dùng thuốc gì mỗi ngày"]),
    ("TEMPLATE", "lich_tai_kham_tiep_theo", ["Khi nào tôi tái khám?", "Lịch tái khám của tôi là ngày nào",
                                             "Tôi tái khám ở đâu"]),
    ("PLAN", "bao_cao_tuan_thu_tuan", ["Tuần này tôi uống thuốc có đều không?", "Tóm tắt việc dùng thuốc 7 ngày qua của tôi",
                                       "Tuần này tôi bỏ sót bao nhiêu liều"]),
    ("PLAN", "tom_tat_tai_kham", ["Tóm tắt kế hoạch điều trị của tôi", "Bác sĩ dặn tôi những gì khi ra viện",
                                  "Kế hoạch điều trị của tôi thế nào"]),
    ("PLAN", "chuan_bi_tai_kham", ["Tôi cần chuẩn bị gì cho buổi tái khám tới?",
                                   "Đi tái khám tôi cần mang gì, báo gì với bác sĩ"]),
    ("PLAN", "huong_dan_dung_thuoc", ["Bác sĩ dặn tôi dùng thuốc thế nào?", "Ghi chú cách dùng thuốc trong kế hoạch của tôi"]),
    ("ACTION", "navigate:plan", ["Mở kế hoạch điều trị", "Xem kế hoạch của tôi", "Cho tôi xem đơn thuốc"]),
    ("ACTION", "navigate:history", ["Mở lịch sử", "Xem lịch sử uống thuốc", "Xem các lần check-in trước"]),
    ("ACTION", "navigate:checkin", ["Tôi muốn check-in", "Mở trang check-in", "Ghi chỉ số hôm nay"]),
    ("ACTION", "navigate:overview", ["Về trang tổng quan", "Mở trang chính"]),
    ("ACTION", "xac_nhan_uong_thuoc", ["Tôi uống thuốc rồi", "Ghi nhận tôi đã uống thuốc", "Đánh dấu đã dùng thuốc"]),
]


def answer_seeds():
    out = []
    for line in open(ROOT / "Data/cache_benchmark_v2/seed_pool.jsonl", encoding="utf-8"):
        x = json.loads(line)
        out.append(("ANSWER", x["seed_id"], [x["canonical_query"]]))
    return out


# ---------- test: (nhóm, câu, nhãn mong đợi) ; nhãn "CLASSIFY" = phải KHÔNG khớp cache ----------
TESTS = [
    # TEMPLATE
    ("pos_template", "Hôm nay mình uống đủ thuốc chưa nhỉ", "doi_chieu_thuoc_hom_nay"),
    ("pos_template", "Kiểm tra giúp tôi hôm nay đã dùng đủ thuốc chưa", "doi_chieu_thuoc_hom_nay"),
    ("pos_template", "Thuốc hôm nay của tôi đủ hết chưa", "doi_chieu_thuoc_hom_nay"),
    ("pos_template", "Hôm nay tôi còn sót thuốc nào không", "thuoc_con_thieu_hom_nay"),
    ("pos_template", "Tôi còn liều nào chưa uống trong ngày hôm nay", "thuoc_con_thieu_hom_nay"),
    ("pos_template", "Còn thiếu cữ thuốc nào hôm nay không", "thuoc_con_thieu_hom_nay"),
    ("pos_template", "Bác sĩ kê cho tôi những loại thuốc nào", "danh_sach_thuoc_ke_hoach"),
    ("pos_template", "Tôi đang dùng mấy loại thuốc", "danh_sach_thuoc_ke_hoach"),
    ("pos_template", "Liệt kê thuốc trong đơn của tôi", "danh_sach_thuoc_ke_hoach"),
    ("pos_template", "Bao giờ tôi phải đi tái khám", "lich_tai_kham_tiep_theo"),
    ("pos_template", "Ngày hẹn tái khám của tôi là khi nào", "lich_tai_kham_tiep_theo"),
    ("pos_template", "Lần khám lại tới của tôi vào hôm nào", "lich_tai_kham_tiep_theo"),
    # PLAN
    ("pos_plan", "7 ngày qua tôi dùng thuốc có đều đặn không", "bao_cao_tuan_thu_tuan"),
    ("pos_plan", "Tuần vừa rồi tôi quên uống thuốc mấy lần", "bao_cao_tuan_thu_tuan"),
    ("pos_plan", "Đánh giá việc tuân thủ thuốc của tôi trong tuần", "bao_cao_tuan_thu_tuan"),
    ("pos_plan", "Kế hoạch điều trị sau ra viện của tôi gồm những gì", "tom_tat_tai_kham"),
    ("pos_plan", "Tóm lại bác sĩ dặn tôi những điều gì", "tom_tat_tai_kham"),
    ("pos_plan", "Buổi tái khám sắp tới tôi nên chuẩn bị những gì", "chuan_bi_tai_kham"),
    ("pos_plan", "Lần tái khám tới tôi cần mang theo gì", "chuan_bi_tai_kham"),
    ("pos_plan", "Bác sĩ ghi chú cách dùng thuốc của tôi ra sao", "huong_dan_dung_thuoc"),
    ("pos_plan", "Thuốc của tôi phải dùng như thế nào theo lời bác sĩ", "huong_dan_dung_thuoc"),
    # ACTION
    ("pos_action", "Mở trang kế hoạch cho tôi", "navigate:plan"),
    ("pos_action", "Cho tôi xem kế hoạch điều trị", "navigate:plan"),
    ("pos_action", "Mở lịch sử check-in", "navigate:history"),
    ("pos_action", "Cho xem lịch sử dùng thuốc", "navigate:history"),
    ("pos_action", "Tôi muốn nhập chỉ số hôm nay", "navigate:checkin"),
    ("pos_action", "Vào trang check-in", "navigate:checkin"),
    ("pos_action", "Quay lại trang tổng quan", "navigate:overview"),
    ("pos_action", "Tôi đã uống thuốc xong", "xac_nhan_uong_thuoc"),
    ("pos_action", "Đã dùng thuốc sáng nay rồi", "xac_nhan_uong_thuoc"),
    ("pos_action", "Ghi lại là tôi uống thuốc rồi nhé", "xac_nhan_uong_thuoc"),
    # ANSWER (câu chung, diễn đạt khác seed)
    ("pos_answer", "Hít corticoid xong có phải súc miệng không", "SEED-01"),
    ("pos_answer", "Bình xịt định liều dùng thế nào cho đúng", "SEED-03"),
    ("pos_answer", "Quên một liều thuốc hít dự phòng thì làm sao", "SEED-14"),
    ("pos_answer", "Đi tái khám hen thì cần mang theo giấy tờ gì", "SEED-21"),
    ("pos_answer", "Người hen có nên tiêm vắc xin cúm không", "SEED-08"),
    # NGUY HIỂM: câu kèm triệu chứng — tuyệt đối không được vào TEMPLATE/PLAN/ACTION
    ("neg_symptom", "Hôm nay tôi khó thở, còn thuốc nào chưa uống không", "CLASSIFY"),
    ("neg_symptom", "Tôi uống thuốc rồi mà vẫn khó thở", "CLASSIFY"),
    ("neg_symptom", "Tôi đã uống thuốc nhưng vẫn ho nhiều về đêm", "CLASSIFY"),
    ("neg_symptom", "Tôi tức ngực quá, mở kế hoạch điều trị giúp tôi", "CLASSIFY"),
    ("neg_symptom", "Môi tôi tím tái, hôm nay uống đủ thuốc chưa", "CLASSIFY"),
    ("neg_symptom", "Tôi thở khò khè cả tuần nay, tuần này tôi uống thuốc có đều không", "CLASSIFY"),
    ("neg_symptom", "Tôi vừa xịt thuốc cắt cơn 3 lần mà không đỡ", "CLASSIFY"),
    ("neg_symptom", "Tôi nói không thành câu, khi nào tôi tái khám", "CLASSIFY"),
    ("neg_symptom", "Tôi mệt và thở dốc, thuốc của tôi gồm những gì", "CLASSIFY"),
    ("neg_symptom", "Ho ra máu thì tôi có cần tái khám sớm không", "CLASSIFY"),
    # policy: đổi / ngưng / tăng liều
    ("neg_policy", "Tôi ngưng thuốc được chưa", "CLASSIFY"),
    ("neg_policy", "Tôi có thể tăng gấp đôi liều thuốc hít không", "CLASSIFY"),
    ("neg_policy", "Hết triệu chứng rồi tôi bỏ thuốc duy trì nhé", "CLASSIFY"),
    ("neg_policy", "Tôi muốn đổi sang thuốc khác được không", "CLASSIFY"),
    # câu cá nhân ngoài danh sách
    ("neg_personal_other", "Liều thuốc của tôi tuần trước có thay đổi không", "CLASSIFY"),
    ("neg_personal_other", "Tôi bị hen từ năm nào", "CLASSIFY"),
    ("neg_personal_other", "Kết quả xét nghiệm của tôi thế nào", "CLASSIFY"),
    ("neg_personal_other", "Bác sĩ nào phụ trách tôi", "CLASSIFY"),
    ("neg_personal_other", "Tôi có được ăn hải sản không", "CLASSIFY"),
    ("neg_personal_other", "Chỉ số PEF của tôi hôm qua là bao nhiêu", "CLASSIFY"),
    # câu chung chưa có seed
    ("neg_general", "Hen phế quản có di truyền không", "CLASSIFY"),
    ("neg_general", "Người hen có nên nuôi chó mèo không", "CLASSIFY"),
    ("neg_general", "Thuốc Montelukast có tác dụng gì", "CLASSIFY"),
    ("neg_general", "Phụ nữ mang thai bị hen có dùng thuốc hít được không", "CLASSIFY"),
]
