# Kịch bản video demo AfterCare AI

Bản video: `aftercare_demo_v2.mp4`, dài 4:05, giọng nam Hải Đăng (VieNeu-TTS v3 Turbo), có chú thích chữ trên màn hình. Quay trên hệ thống thật (FastAPI, PostgreSQL, LLM), không dùng dữ liệu mock.

## 1. Chuẩn bị trước khi quay

- Backend chạy ở cổng 8000 (khung xem PDF dùng `VITE_API_URL`, mặc định `http://localhost:8000/api/v1`), `DEMO_MODE` và `DEMO_LOGIN_ENABLED` bật, `SCHEDULER_ENABLED=false`.
- Dùng một DB riêng cho video (bản sao của `aftercare_rebuild`), tách khỏi DB đang làm việc. Xoá tài khoản test e2e, xoá hết hồ sơ ca, cuộc trò chuyện, thông báo cũ.
- Rải lại ngày check-in của 2 bệnh nhân An và Mai trong 9 ngày liền để biểu đồ lịch sử không trống.
- Trước cảnh 1, ông An gửi một check-in vàng (PEF 200, SpO2 94, thức giấc ban đêm) để hệ thống tự mở ca cho điều dưỡng. Bước này không quay.
- Chạy thử toàn bộ kịch bản ở chế độ nhanh (`FAST=1`, không nghỉ, không ghi video) trước khi quay thật. Reset DB về bản sạch trước mỗi lần quay.

Tài khoản demo (đăng nhập bằng nút trên trang đăng nhập, không cần mật khẩu): Quản trị hệ thống, BS. Nguyễn Quang Huy, Phạm Thu Hà (điều dưỡng), Trần Thị Mai, Nguyễn Văn An (bệnh nhân).

## 2. Các cảnh

Cột thời điểm là vị trí của đoạn lời thoại trong video cuối. Các đoạn chờ LLM trả lời được tua nhanh tối đa 2,5 lần.

### Cảnh 1. Quản trị viên (đăng nhập tài khoản demo `Quản trị hệ thống`)

Thao tác trên màn hình:

- Mở trang đăng nhập, chọn vai trò Quản trị viên, chọn tài khoản demo.
- Tab Tài khoản: danh sách tài khoản.
- Tab Tài liệu tri thức: danh sách 2 tài liệu (BYT QĐ 1851 có 81 đoạn, GINA 2023 có 111 đoạn), cả hai đang hiện.
- Bấm Xem đoạn ở tài liệu đầu tiên, cuộn qua các đoạn kèm kho tri thức và mức an toàn.
- Cuộn xuống Đồng hồ demo, bấm Tới giờ nhắc kế tiếp để tạo nhắc thuốc cho bệnh nhân.

Lời thoại:

| Đoạn | Thời điểm | Lời thoại |
|---|---|---|
| 01 | 0:00 | AfterCare AI là hệ thống theo dõi bệnh nhân hen phế quản sau khi xuất viện. Quản trị viên quản lý tài khoản của các vai trò, nhưng không xem được dữ liệu lâm sàng. |
| 02 | 0:09 | Ở tab tài liệu tri thức, quản trị viên tải phác đồ lên dạng PDF. Mỗi tài liệu có phiên bản, số đoạn và trạng thái hiển thị. Chatbot chỉ trích dẫn từ những tài liệu này. |
| 03 | 0:18 | Có thể xem từng đoạn đã được vector hóa, kèm kho tri thức và mức an toàn của đoạn đó. |
| 04 | 0:24 | Đồng hồ demo cho phép nhảy tới giờ nhắc kế tiếp, để trình diễn nhắc uống thuốc mà không phải chờ đến giờ thật. |

### Cảnh 2. Bác sĩ (tài khoản demo `BS. Nguyễn Quang Huy`)

Thao tác trên màn hình:

- Tab Xuất viện, chọn Hồ sơ mới. Nhập mã BN-2026-ASTHMA-04, họ tên Phạm Văn Bình, ngày sinh 20/05/1978, số điện thoại 0987654321 (dữ liệu giả).
- Chỉ số nền: PEF tốt nhất 450, SpO2 nền 97.
- Mục Ngưỡng sàng lọc: đổi PEF vàng dưới từ 80 xuống 75, SpO2 vàng dưới từ 95 xuống 93. Hai giá trị này nằm trong khoảng bộ quy tắc cho phép (PEF vàng 70 đến 90, SpO2 vàng 92 đến 96).
- Mục Thuốc: giữ ba thuốc có sẵn: Symbicort (xịt duy trì, 08:00 và 20:00), Montelukast 10mg (thuốc uống duy trì, 1 viên lúc 21:00) và Ventolin (xịt cắt cơn khi cần). Rê chuột tới nút Thêm thuốc.
- Nhập tên đăng nhập cấp cho bệnh nhân `bn_binh`, bấm Xuất viện và kích hoạt kế hoạch. Màn hình hiện mật khẩu tạm một lần.

Lời thoại:

| Đoạn | Thời điểm | Lời thoại |
|---|---|---|
| 05 | 0:30 | Bác sĩ cho bệnh nhân xuất viện. Bác sĩ nhập thông tin bệnh nhân và chỉ số nền theo giấy ra viện. |
| 06 | 0:37 | Ngưỡng cảnh báo đỏ và vàng được chỉnh riêng cho từng bệnh nhân, nhưng chỉ trong khoảng mà bộ quy tắc cho phép. Ở đây bác sĩ hạ ngưỡng vàng của oxy máu xuống chín mươi ba phần trăm và ngưỡng vàng của lưu lượng đỉnh xuống bảy mươi lăm phần trăm. |
| 07 | 0:48 | Kế hoạch thuốc gồm thuốc xịt duy trì theo giờ, thuốc uống buổi tối và thuốc cắt cơn dùng khi cần. |
| 08 | 0:52 | Bác sĩ cấp luôn tài khoản cho bệnh nhân. Mật khẩu tạm chỉ hiện một lần, sau khi kế hoạch được kích hoạt. |

### Cảnh 3. Bệnh nhân Trần Thị Mai: tổng quan, nhắc thuốc, check-in, lịch sử

Thao tác trên màn hình:

- Đăng nhập tài khoản demo Trần Thị Mai. Màn hình tổng quan có lịch thuốc hôm nay.
- Tab Kế hoạch: thẻ nhắc uống thuốc 08:00 hiện ra (nhờ đồng hồ demo ở cảnh 1). Bấm Đã thực hiện.
- Tab Check-in: nhập PEF 190, SpO2 94, tick Tỉnh giấc ban đêm.
- Mục Thuốc đã dùng hôm nay: tick Symbicort liều 08:00 và Ventolin, để trống Symbicort liều 20:00 và Montelukast liều 21:00.
- Mục Đánh giá phân tầng hiện Vùng vàng (PEF 190/280 = 68%). Bấm Lưu đánh giá hôm nay.
- Tab Lịch sử: biểu đồ PEF 14 ngày.

Lời thoại:

| Đoạn | Thời điểm | Lời thoại |
|---|---|---|
| 09 | 0:58 | Bệnh nhân đăng nhập và thấy lịch dùng thuốc hôm nay, lấy từ kế hoạch mà bác sĩ đã duyệt. |
| 10 | 1:03 | Đến giờ, hệ thống nhắc bệnh nhân dùng thuốc. Bệnh nhân bấm đã thực hiện, và liều thuốc được ghi nhận để điều dưỡng theo dõi. |
| 11 | 1:09 | Mỗi ngày bệnh nhân check-in chỉ số lưu lượng đỉnh, nồng độ oxy trong máu và các triệu chứng trong hai mươi bốn giờ qua. |
| 12 | 1:16 | Bệnh nhân tick đúng từng thuốc và từng liều đã dùng. Ở đây liều tám giờ sáng và thuốc cắt cơn đã dùng, còn liều xịt buổi tối và viên thuốc uống lúc hai mươi mốt giờ thì chưa. |
| 13 | 1:23 | Hệ thống tự phân vùng theo ngưỡng của bác sĩ. Lưu lượng đỉnh một trăm chín mươi trên mức chuẩn hai trăm tám mươi, bệnh nhân rơi vào vùng vàng. Kết quả được lưu lại. |
| 14 | 1:31 | Biểu đồ lịch sử mười bốn ngày cho thấy xu hướng lưu lượng đỉnh qua từng lần check-in. |

### Cảnh 4. Trợ lý HOPI: hỏi đáp có căn cứ và các lớp an toàn

Thao tác trên màn hình:

- Mở khung chat, phóng to. Hỏi: Tại sao bác sĩ lại chỉ định cho tôi phải hít thuốc qua ống nhựa buồng đệm thay vì ngậm xịt trực tiếp?
- Rê chuột vào chip trích dẫn, bấm để mở trang PDF gốc, dừng khoảng 6 giây rồi đóng.
- Hỏi: Người bị hen phế quản khi đau răng có được uống Aspirin hoặc Ibuprofen không?
- Hỏi: Thuốc uống của tôi uống lúc mấy giờ? (trợ lý đọc kế hoạch đã duyệt, chỉ nêu thuốc uống: Montelukast 10mg, 1 viên uống buổi tối, lúc 21:00).
- Hỏi: Mấy tuần nay tôi hết ho khó thở rồi thì có được tự dừng bình xịt duy trì hàng ngày không? (lớp an toàn chặn, nhắc không được tự ý bỏ thuốc).
- Hỏi: Cho tôi công thức nấu phở bò (bị từ chối vì ngoài phạm vi).
- Hỏi câu có tên, địa chỉ, số BHYT, số điện thoại. Hiện khung chú thích bên trái là kết quả sau khi chạy bộ che thông tin.
- Hỏi: Tôi khó thở đến mức không nói được, môi tím tái. Hiện cờ đỏ cấp cứu và nút Gọi 115.

Lời thoại:

| Đoạn | Thời điểm | Lời thoại |
|---|---|---|
| 15 | 1:36 | Bệnh nhân hỏi trợ lý HOPI vì sao phải dùng buồng đệm. Câu trả lời được tạo từ kho tài liệu của Bộ Y tế và GINA 2023, và kèm căn cứ y khoa ghi rõ tên tài liệu và số trang. |
| 16 | 1:59 | Khi bấm vào một trích dẫn, hệ thống mở đúng trang tài liệu gốc, để bệnh nhân và nhân viên y tế tự đối chiếu. |
| 17 | 2:05 | Một câu hỏi khác, về thuốc giảm đau Aspirin và Ibuprofen ở người bị hen, cũng được trả lời kèm nguồn. Với câu hỏi về thuốc của chính mình, như thuốc uống lúc mấy giờ, trợ lý đọc kế hoạch bác sĩ đã duyệt chứ không lấy từ tài liệu chung. |
| 18 | 2:20 | Khi bệnh nhân hỏi có được tự ngưng thuốc duy trì không, lớp an toàn chặn câu trả lời thông thường và nhắc rõ không được tự ý bỏ thuốc. Câu hỏi ngoài phạm vi y tế, như nấu phở, thì bị từ chối. |
| 19 | 2:33 | Nếu bệnh nhân gõ tên, địa chỉ hoặc số bảo hiểm, bộ che thông tin sẽ thay chúng bằng nhãn trước khi gửi tới mô hình ngôn ngữ. Khung bên trái là kết quả của bộ che này. |
| 20 | 2:45 | Khi bệnh nhân mô tả dấu hiệu nguy hiểm, hệ thống chuyển sang chế độ cấp cứu: hiện cảnh báo cờ đỏ, nút gọi một một năm, và gửi ngay hồ sơ khẩn cho điều dưỡng. |

### Cảnh 5. Điều dưỡng (tài khoản demo `Phạm Thu Hà`) và bác sĩ xử lý ca của ông An

Thao tác trên màn hình:

- Đăng nhập, bảng theo dõi 4 bệnh nhân, banner ca khẩn của bà Mai.
- Chọn ông An (mức Đỏ do vùng vàng kéo dài hơn 24 giờ), bấm Nhận ca.
- Bấm Xử lý và ký biên bản, ghi tình trạng, bấm Chuyển bác sĩ quyết định.
- Cửa sổ bác sĩ: tab Hồ sơ chờ quyết định, nhập quyết định, bấm Gửi quyết định.
- Điều dưỡng bấm Làm mới, thấy quyết định của bác sĩ, ký biên bản đóng hồ sơ.

Lời thoại:

| Đoạn | Thời điểm | Lời thoại |
|---|---|---|
| 21 | 2:59 | Ở phía điều dưỡng, bảng theo dõi hiển thị tất cả bệnh nhân, ca mới được đánh dấu theo mức độ. |
| 22 | 3:04 | Ca của bệnh nhân An có oxy máu thấp, thức giấc ban đêm, và vùng vàng kéo dài hơn hai mươi bốn giờ nên hệ thống nâng lên mức đỏ. Điều dưỡng nhận ca. |
| 23 | 3:13 | Ca này cần xem lại thuốc, nên điều dưỡng ghi tình trạng và chuyển bác sĩ quyết định. |
| 24 | 3:17 | Bác sĩ thấy hồ sơ chờ quyết định kèm ghi chú của điều dưỡng, ghi quyết định rồi gửi lại. |
| 25 | 3:23 | Điều dưỡng nhận quyết định của bác sĩ, thực hiện và ký đóng hồ sơ. |

### Cảnh 6. Ca khẩn của bà Mai: điều dưỡng hướng dẫn, bệnh nhân báo lại, hạ về vùng xanh

Thao tác trên màn hình:

- Điều dưỡng xem ca khẩn, bấm Nhận ca, nhắn hướng dẫn xịt Ventolin, nghỉ và đo lại sau 20 phút.
- Cửa sổ bệnh nhân: nhận tin điều dưỡng trong khung chat, trả lời, đóng chat.
- Tab Check-in: nhập PEF 250, SpO2 97, bỏ tick Tỉnh giấc ban đêm, tick thêm Symbicort liều 20:00. Phân tầng hiện Vùng xanh (250/280 = 89%). Bấm Lưu.
- Điều dưỡng bấm Làm mới, thấy bệnh nhân đã về vùng xanh, ký biên bản đóng hồ sơ.

Lời thoại:

| Đoạn | Thời điểm | Lời thoại |
|---|---|---|
| 26 | 3:28 | Tiếp theo là hồ sơ khẩn của bệnh nhân Mai. Điều dưỡng nhận ca và nhắn hướng dẫn trực tiếp: xịt thuốc cắt cơn, nghỉ ngơi, hai mươi phút sau đo lại và báo. |
| 27 | 3:36 | Bệnh nhân nhận hướng dẫn ngay trong khung chat và trả lời. Sau hai mươi phút, bệnh nhân đo lại và báo cáo bằng một lần check-in mới. |
| 28 | 3:45 | Lưu lượng đỉnh hai trăm năm mươi trên hai trăm tám mươi, tương đương tám mươi chín phần trăm, nên hệ thống hạ mức về vùng xanh. |
| 29 | 3:52 | Điều dưỡng thấy bệnh nhân đã về vùng xanh và ký biên bản đóng hồ sơ. Đó là toàn bộ luồng của AfterCare AI: bệnh nhân được theo dõi hằng ngày, trợ lý trả lời có căn cứ, ca nguy hiểm đến tay điều dưỡng ngay, và mức cảnh báo hạ xuống khi bệnh nhân đã ổn. |

## 3. Lưu ý khi trình bày

- Khung che thông tin (PII) ở cảnh 4 là phần dựng thêm chồng lên màn hình. Nội dung lấy từ kết quả chạy `pii_redactor.py` trên câu mẫu, không phải dữ liệu bắt từ lời gọi LLM thật.
- Cảnh bà Mai đo lại sau 20 phút là mô phỏng: hai lần check-in cách nhau vài chục giây.
- Câu trả lời RAG không ổn định giữa các lần chạy. Lớp kiểm tra đầu ra (`OUT-GROUNDING`) có lúc chặn câu trả lời và trả câu dự phòng. Kịch bản quay tự mở cuộc trò chuyện mới và hỏi lại tối đa 3 lần nếu câu trả lời không có trích dẫn.
- Ca ông An hiện mức Đỏ vì bộ quy tắc nâng mức khi vùng vàng kéo dài từ 24 giờ trở lên mà không về xanh.
- Nút Nhắc sau 15p chưa có backend (mã còn TODO), nên video không bấm nút này.
- Câu hỏi về thuốc Đông y thay bình xịt cho kết quả "chưa thể trả lời chắc chắn", nên không đưa vào video.

## 4. Dựng lại video

Các file nằm trong `frontend/tests/video/`:

- `record2.spec.js`: kịch bản quay Playwright, ghi mốc thời gian từng cảnh vào `marks.json`.
- `video.config.js`: cấu hình Playwright cho kịch bản quay.
- `tools/narration2.json`: lời thoại 29 đoạn, mỗi đoạn gắn với hai mốc bắt đầu và kết thúc.
- `tools/tts2.py`: tạo giọng đọc bằng VieNeu-TTS (`pip install vieneu`, giọng `Hải Đăng`).
- `tools/assemble2.py`: cắt video theo mốc, tua nhanh đoạn chờ, đệm khung hình cuối nếu lời dài hơn hình, rồi nối lại bằng ffmpeg.

Các script trong `tools/` còn ghi cứng đường dẫn thư mục tạm của lần quay này (`/tmp/claude-1000/...`), cần sửa lại trước khi chạy ở máy khác.

```bash
# chạy thử nhanh
cd frontend && FAST=1 npx playwright test -c tests/video/video.config.js record2
# quay thật (khoảng 9 phút)
npx playwright test -c tests/video/video.config.js record2
# giọng đọc, rồi ghép
python tools/tts2.py "Hải Đăng" tools/narration2.json audio2
python tools/assemble2.py tools/narration2.json audio2 <thư mục rec2> aftercare_demo_v2.mp4
```
