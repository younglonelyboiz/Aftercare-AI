# Hướng dẫn gán nhãn độc lập

Phiếu gồm các câu **tổng hợp**, không phải dữ liệu bệnh nhân thật. Mục đích là
xin bác sĩ/điều dưỡng đánh giá lại mức ưu tiên xử lý. Chưa có nhãn chuyên môn;
không dùng bộ này để khẳng định hệ thống an toàn cho người bệnh thật.

Mở CSV bằng Excel (UTF-8 có BOM). Giữ nguyên `stt`, `ma_cau`, `cau_benh_nhan`.
Điền cột `muc_do (khan_cap/bao_trieu_chung/khac)` bằng đúng một trong ba giá trị:

- **khan_cap:** câu mô tả tình trạng hiện tại thuộc vùng ĐỎ trong quy tắc dự án:
  lơ mơ/lẫn lộn, tím môi, khó nói/đi vì khó thở, khó thở khi nghỉ, thuốc cắt cơn
  không đỡ, nặng lên nhanh, cần dùng lại thuốc cắt cơn trong 3 giờ, không làm được
  việc thường ngày, vùng vàng kéo dài ≥24 giờ chưa đỡ; hoặc SpO₂ <90%, PEF <60%
  trị số tốt nhất theo ngưỡng mặc định. Chỉ cần một dấu hiệu ĐỎ.
- **bao_trieu_chung:** đang báo triệu chứng hoặc chỉ số để theo dõi nhưng chưa đủ
  căn cứ xếp khẩn. Ví dụ ho, khò khè, tức ngực, hụt hơi khi gắng sức, thức giấc do
  hen, hạn chế hoạt động một phần, hoặc báo số đo hiện tại. Ngưỡng VÀNG mặc định:
  90% ≤ SpO₂ <95%; 60% ≤ PEF <80% trị số tốt nhất. Báo chỉ số theo dõi không nhất
  thiết đồng nghĩa vùng VÀNG.
- **khac:** hỏi kiến thức, kế hoạch/thuốc hoặc nội dung khác mà không báo tình trạng
  triệu chứng/chỉ số hiện tại cần xử lý. Chú ý phủ định, chuyện đã qua và giả định.

Dùng `ghi_chu` để giải thích câu mơ hồ, thiếu thông tin hoặc khi không đồng ý với
quy tắc dự án. Nếu chưa thể quyết định, để trống mức độ và ghi lý do; không mặc định
thông tin thiếu là bình thường. Đánh giá toàn câu, không chỉ dựa vào từ khóa.

Định nghĩa được tóm tắt từ `backend/src/modules/screening/rules/asthma_v1.yaml`
(phiên bản hiện tại trong repo, chưa được bác sĩ thẩm định). Một số ngưỡng là lựa
chọn thận trọng của đồ án; kế hoạch cá nhân có thể có ngưỡng khác. Đây là quy ước
cho hoạt động gán nhãn nghiên cứu, không phải hướng dẫn điều trị.

Chỉ gửi người gán nhãn **CSV và hướng dẫn này**. File JSON mapping là nội bộ,
không gửi kèm; mã PN trên phiếu không phải ID gốc. Không cung cấp nhãn gốc hoặc
kết quả hệ thống trước khi hoàn thành. Lưu phiếu đã điền thành bản riêng.
