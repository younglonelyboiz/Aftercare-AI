# Kiểm thử upload PDF trên web local

## Kết quả

Luồng upload → xử lý nền → tạo chunk/vector → xem chunk → ẩn bản thử: **đạt**.
Đây là test qua Chromium trên giao diện thật, backend và database thật; không mock API.

- Web: http://localhost:5173.
- File: [byt-trang-15-test-upload.pdf](byt-trang-15-test-upload.pdf), 1 trang, trích trang PDF 15 từ tài liệu BYT có sẵn.
- Khóa tài liệu: `smoke_upload_1796844999022`.
- Mã tài liệu: `0675117b-5c47-408a-8c66-1635abd03bdb`.
- Phiên bản: `smoke-v1`.
- Upload trả HTTP 202.
- Thời gian từ khi bắt đầu theo dõi xử lý đến khi UI có nút xem đoạn: 21.03 giây.
- Có 6 chunk, mỗi chunk có vector 1024 chiều trong database, trang nguồn là trang 1 của PDF thử.
- Không nhập trang cấp cứu/cảnh báo: các chunk thuộc Kho 2 như thiết kế.
- Không có lỗi JavaScript được ghi nhận hoặc HTTP >=400 ở các request quản trị tri thức được theo dõi.
- Sau kiểm tra, đã ẩn bản thử: trạng thái `THU_HOI`, xử lý `XONG`. Bản thử vẫn còn để xem lại trên UI.

## Các bước đã thực hiện

1. Tạo PDF ngắn từ một trang tài liệu thật, dùng khóa mới để không thay phiên bản của hai tài liệu cũ.
2. Đăng nhập tài khoản admin demo qua giao diện web.
3. Mở tab “Tài liệu tri thức”, điền khóa, phiên bản, tên hiển thị và chọn PDF.
4. Bấm “Tải lên và tạo vector”; kiểm tra HTTP 202 và trạng thái xử lý trên UI.
5. Chờ xử lý hoàn tất, bấm “Xem đoạn”, mở nội dung chunk và chụp màn hình.
6. Đọc database để đối chiếu số vector, chiều vector và trang nguồn của đúng tài liệu thử.
7. Bấm “Ẩn” trên UI; kiểm tra nút chuyển thành “Hiện” và trạng thái DB thành THU_HOI.

## Giới hạn và phát hiện về nội dung

Luồng đang chạy vẫn cho kết quả của extractor Docling mặc định, không có metadata extractor/audit
của nhánh đối chiếu mới. Không đổi cấu hình backend trong lượt test này.

Câu “Giới hạn bất kỳ hoạt động nào do hen?” chưa có trong các chunk được upload tạo ra.
Đây là lỗi đọc bảng đã biết của nhánh cũ. Vì vậy trạng thái xử lý XONG chỉ xác nhận pipeline
thực thi thành công, không bảo đảm giữ đủ nội dung PDF. Chưa test OCR scan, PDF nhiều trang,
PDF lỗi hoặc IR mới trên UI trong lượt này.

## Bằng chứng

- [Form trước khi upload](01-upload-form.png).
- [Trạng thái đang xử lý](02-processing.png).
- [Nội dung chunk trên web](03-chunks.png).
- [Bản thử đã được ẩn](04-hidden-after-test.png).
- [Request, kết quả và đối chiếu database](result.json).
- [Script kiểm thử](test_upload.cjs).

Script tạo một tài liệu thật mỗi lần chạy, rồi ẩn bản đó sau kiểm tra; không phải unit test
không có tác dụng phụ. Lần dò selector ban đầu chưa upload tài liệu; script được chỉnh dùng
role `tab` đúng với giao diện trước khi chạy lượt thành công này.
