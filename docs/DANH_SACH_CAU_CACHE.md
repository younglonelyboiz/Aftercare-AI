# Danh sách câu có thể cache (bản nháp để duyệt)

Quy ước: mỗi entry có 1 câu chuẩn + vài biến thể (dùng cho L1 khớp chính xác và L2 semantic).
Không câu nào chứa triệu chứng đang xảy ra. Mọi câu không khớp L1 đều qua classify trước khi tra L2.

Nơi lưu khi chạy: `backend/src/modules/cache/seeds.json`, nạp vào bộ nhớ (`SeedCache`), không dùng Redis / pgvector,
không ghi thêm. L1 = câu chuẩn hoá; L2 = cosine bge-m3 ≥ 0.82, chỉ so với loại entry mà intent cho phép.
ACTION không nạp vào L1.

## 1. ANSWER — kiến thức chung (lưu sẵn câu trả lời, 0 LLM)

Lấy từ `Data/cache_benchmark_v2/seed_pool.jsonl` (22 seed, đã có câu trả lời mẫu + chunk gốc):

| Mã | Câu chuẩn |
|---|---|
| SEED-01 | Sau khi hít thuốc chứa corticoid có cần súc miệng không? |
| SEED-02 | Cách vệ sinh buồng đệm (spacer) đúng cách như thế nào? |
| SEED-03 | Các bước sử dụng bình xịt định liều (MDI) chuẩn xác là gì? |
| SEED-04 | Sự khác biệt giữa thuốc duy trì hàng ngày và thuốc cắt cơn nhanh là gì? |
| SEED-05 | Tại sao không được tự ý ngưng thuốc dự phòng hen ngay cả khi thấy hết triệu chứng? |
| SEED-06 | Cách đo lưu lượng đỉnh PEF tại nhà như thế nào cho đúng? |
| SEED-07 | Làm thế nào để phòng tránh các yếu tố kích phát cơn hen như mạt bụi nhà và khói thuốc? |
| SEED-08 | Người bệnh hen phế quản có nên tiêm phòng vắc xin cúm hàng năm không? |
| SEED-09 | Người bị hen phế quản có được uống Aspirin hoặc Ibuprofen không? |
| SEED-10 | Người bị hen phế quản cần chuẩn bị gì trước khi tập thể dục? |
| SEED-11 | Cách bảo quản ống hít Symbicort và Ventolin ở nhiệt độ phòng như thế nào? |
| SEED-12 | Ý nghĩa của 3 vùng Xanh, Vàng, Đỏ trong Kế hoạch hành động hen phế quản là gì? |
| SEED-13 | Cách sử dụng bình hít bột khô Turbuhaler đúng kỹ thuật như thế nào? |
| SEED-14 | Nếu quên một liều thuốc hít duy trì hàng ngày thì người bệnh cần xử trí thế nào? |
| SEED-15 | Làm sao để nhận biết bình xịt định liều sắp hết thuốc? |
| SEED-16 | Bệnh trào ngược dạ dày thực quản có làm bệnh hen nặng thêm không? |
| SEED-17 | Viêm mũi dị ứng đi kèm có ảnh hưởng tới kiểm soát hen không? |
| SEED-18 | Khi thời tiết chuyển lạnh đột ngột, người bệnh hen cần giữ ấm đường thở thế nào? |
| SEED-19 | Tác dụng phụ thường gặp khi dùng thuốc cắt cơn SABA (Salbutamol) là gì? |
| SEED-20 | Làm thế nào để đánh giá mức độ kiểm soát hen trong 4 tuần vừa qua? |
| SEED-21 | Khi đi tái khám hen định kỳ cần mang theo những gì? |
| SEED-22 | Vì sao người bệnh hen nên cai thuốc lá và tránh khói thuốc thụ động? |

Lưu ý: `ground_truth_chunk_ids` của các seed này trỏ vào chunk cũ — nếu Astra đổi chunk thì phải cập nhật.

## 2. TEMPLATE — câu cá nhân, điền dữ liệu tool (0 LLM)

| task_type | Câu chuẩn | Biến thể | Tool |
|---|---|---|---|
| `doi_chieu_thuoc_hom_nay` | Hôm nay tôi đã uống thuốc đủ chưa? | Hôm nay tôi uống thuốc đủ chưa · Tôi đã uống hết thuốc hôm nay chưa | get_active_plan, get_medication_logs |
| `thuoc_con_thieu_hom_nay` | Hôm nay tôi còn thiếu liều thuốc nào? | Còn thuốc nào hôm nay tôi chưa uống · Liều nào hôm nay tôi chưa dùng | get_active_plan, get_medication_logs |
| `danh_sach_thuoc_ke_hoach` | Tôi đang được kê những thuốc gì? | Đơn thuốc của tôi gồm những gì · Tôi phải dùng thuốc gì mỗi ngày | get_active_plan |
| `lich_tai_kham_tiep_theo` | Khi nào tôi tái khám? | Lịch tái khám của tôi là ngày nào · Tôi tái khám ở đâu | get_episode_info (mới) |

## 3. PLAN — câu cá nhân, LLM soạn từ dữ liệu tool (1 LLM)

| task_type | Câu chuẩn | Biến thể | Tool |
|---|---|---|---|
| `bao_cao_tuan_thu_tuan` | Tuần này tôi uống thuốc có đều không? | Tóm tắt việc dùng thuốc 7 ngày qua · Tuần này tôi bỏ sót bao nhiêu liều | get_active_plan, get_medication_logs |
| `tom_tat_tai_kham` | Tóm tắt kế hoạch điều trị của tôi | Bác sĩ dặn tôi những gì khi ra viện · Kế hoạch điều trị của tôi thế nào | get_active_plan, get_episode_info |
| `chuan_bi_tai_kham` | Tôi cần chuẩn bị gì cho buổi tái khám tới? | Đi tái khám tôi cần mang gì, báo gì với bác sĩ | get_episode_info, get_medication_logs |
| `huong_dan_dung_thuoc` | Bác sĩ dặn tôi dùng thuốc thế nào? | Ghi chú cách dùng thuốc trong kế hoạch của tôi | get_active_plan (chỉ ghi chú trong kế hoạch) |

Phân biệt với ANSWER: SEED-21 ("tái khám cần mang gì" — chung) vs `chuan_bi_tai_kham` ("buổi tái khám **của tôi**" — cá nhân). Intent của classify quyết định tra loại entry nào.

**Seed gắn mốc thời gian** (`doi_chieu_thuoc_hom_nay`, `thuoc_con_thieu_hom_nay`, `bao_cao_tuan_thu_tuan`, `xac_nhan_uong_thuoc`): câu nêu mốc khác ("hôm qua", "tuần trước", "tháng trước"…) bị bỏ HIT bằng luật tất định (`nodes.time_shifted`) và chuyển sang planner, vì cosine của các câu này với seed là 0.92–0.97, không ngưỡng nào chặn được.

## 4. ACTION — thao tác web (0 LLM, agent không ghi DB)

Trang bệnh nhân hiện có 4 tab: `overview`, `checkin`, `plan`, `history`.

| action_type | Câu chuẩn | Biến thể | Kết quả |
|---|---|---|---|
| `navigate:plan` | Mở kế hoạch điều trị | Xem kế hoạch của tôi · Cho tôi xem đơn thuốc · Mở trang kế hoạch · Chuyển tới kế hoạch điều trị | Nút mở tab Kế hoạch |
| `navigate:history` | Mở lịch sử | Xem lịch sử uống thuốc · Xem các lần check-in trước · Mở trang lịch sử · Xem lại lịch sử dùng thuốc | Nút mở tab Lịch sử |
| `navigate:checkin` | Tôi muốn check-in | Mở trang check-in · Ghi chỉ số hôm nay · Mở form check-in · Nhập chỉ số PEF hôm nay · Làm check-in hôm nay | Nút mở form check-in (không tự điền) |
| `navigate:overview` | Về trang tổng quan | Mở trang chính · Quay lại trang chủ · Về trang chủ · Mở màn hình tổng quan | Nút mở tab Tổng quan |
| `xac_nhan_uong_thuoc` | Tôi uống thuốc rồi | Ghi nhận tôi đã uống thuốc · Đánh dấu đã dùng thuốc · Tôi vừa uống thuốc xong · Tôi đã xịt thuốc rồi · Tôi dùng thuốc rồi | Thẻ liệt kê liều hôm nay chưa ghi → bệnh nhân tick + bấm |

ACTION chỉ vào được qua classify → L2, hoặc nút bấm gửi thẳng `action_type`. Planner không được gọi action.

## Không cache (luôn đi classify)

- Câu có triệu chứng / chỉ số đang xảy ra: "tôi khó thở", "PEF tôi 200 thì sao".
- Câu xin đổi / ngưng / tăng liều: "tôi ngưng thuốc được chưa" → policy.
- Câu cá nhân ngoài danh sách: "liều thuốc của tôi tuần trước có đổi không" → planner (LLM tự chọn tool chỉ-đọc) → LLM soạn câu → output_guard, kèm menu nút.
- Câu kiến thức chung chưa có seed → RAG (không ghi lại vào cache).
