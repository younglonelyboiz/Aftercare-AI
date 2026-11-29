# Kiến trúc C4 — Aftercare-AI bản xây lại

Ngày: 29/11/2026. Trạng thái: **thiết kế mục tiêu**, không phải mô tả hệ thống đã triển khai. Phạm vi là MVP theo dõi hen sau xuất viện với dữ liệu mô phỏng.

## Đọc theo thứ tự

| Mức | Tài liệu | Câu hỏi được trả lời |
|---|---|---|
| C1 | [System Context](C1-SYSTEM-CONTEXT.md) | Ai sử dụng hệ thống, hệ thống phục vụ gì và phụ thuộc bên ngoài nào? |
| C2 | [Container](C2-CONTAINER.md) | Những ứng dụng, tiến trình và kho dữ liệu nào tạo thành hệ thống? |
| C3 | [Component](C3-COMPONENT.md) | Backend và worker được chia thành các thành phần trách nhiệm nào? |

Sơ đồ dùng Mermaid flowchart với ngữ nghĩa C4: mỗi nút ghi loại, tên và trách nhiệm/công nghệ; mỗi mũi tên ghi quan hệ. Khung bao thể hiện ranh giới hệ thống hoặc container. Mũi tên chỉ bên gọi/ghi/đọc; kết quả trả về được hiểu là cùng tương tác. C2 “container” là đơn vị ứng dụng hoặc lưu trữ, không nhất thiết là Docker container. C3 là module bên trong một container, không phải microservice.

## Cơ sở và quyết định thiết kế

Ưu tiên [phạm vi](../01-SCOPE.md), [chức năng](../02-FEATURES.md), [use case](../03-USE_CASES.md), [thiết kế dữ liệu hiện tại](../DATABASE_DESIGN.md) và [luồng dữ liệu](../DATA_FLOW.md). `04-DATABASE-DESIGN.md` là bản phác thảo cũ, không dùng làm đặc tả hiện hành.

Các lựa chọn kỹ thuật là thiết kế mục tiêu, chưa triển khai; quyết định một đội chung và ADR-001 được giữ như đã chốt, các chi tiết hạ tầng khác là đề xuất:

- Đã chốt **một đội điều dưỡng chung** và gắn **bác sĩ phụ trách trực tiếp trên đợt theo dõi (`care_episodes`)**; bỏ phân vùng đa đội, ca trực 24/7 và bàn giao ca (`UC-SH-01` chuyển sang Hướng phát triển).
- Web React/Vite, backend Python/FastAPI theo mô hình một ứng dụng chia module, worker Python chạy riêng. Cách này tận dụng nền hiện có và giữ giao dịch nghiệp vụ trong một backend; chưa có nhu cầu buộc phải tách microservice.
- PostgreSQL lưu nghiệp vụ và audit (không dùng bảng `outbox_events` hay `submission_requests` riêng; dùng khóa chống trùng trực tiếp và cột trạng thái/lease). Kho vector PostgreSQL/pgvector hiện có giữ nguyên dữ liệu; vẽ riêng để phân biệt trách nhiệm, chưa quyết định dùng chung máy chủ hay database vật lý.
- Tài liệu nguồn được lưu trong kho tệp được kiểm soát, backend cấp nội dung theo quyền. Local volume hay object storage sẽ quyết định ở thiết kế triển khai.
- Thông báo trong ứng dụng là kênh cơ sở được đề xuất. Email/SMS/push là điểm mở, chưa đưa nhà cung cấp cụ thể vào kiến trúc bắt buộc.
- [ADR-001](../decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md) đã chọn Redis L1 + PostgreSQL/pgvector L2 cho bản xây lại; C2/C3 thể hiện các phụ thuộc này. Cache mặc định tắt đến khi gate an toàn đạt, không phải quyết định hoãn sang sau MVP. L2 dùng bảng mới, không sửa kho vector giữ lại; nguồn thu hồi phải vô hiệu cache theo phiên duyệt.
- Nhà cung cấp mô hình AI đặt ngoài ranh giới Aftercare-AI; lựa chọn nhà cung cấp/model còn mở. Các module gọi qua một gateway.

Không chuyển dữ liệu nghiệp vụ cũ; giữ kho vector theo tài liệu bản xây lại. Việc viết bộ C4 không thực hiện thao tác trên database.

## Các nguyên tắc xuyên suốt

1. Chỉ bác sĩ phụ trách đợt mới có quyền xác nhận kế hoạch, thay đổi điều trị, kết thúc hoặc gia hạn đợt.
2. AI hỗ trợ hiểu lời kể, hỏi đáp và tóm tắt. Bộ quy tắc phiên bản hóa quyết định sàng lọc; nội dung AI không tự thành quyết định chuyên môn.
3. Quyền kiểm tra phía máy chủ theo vai trò, bệnh nhân và đợt theo dõi; admin không mặc nhiên đọc hồ sơ và hội thoại.
4. Hướng dẫn khẩn theo quy tắc được duyệt không chờ LLM, lưu dữ liệu thành công hay nhân viên nhận việc. Giao diện có hướng dẫn dự phòng, không tự kết luận an toàn khi máy chủ lỗi.
5. Giao dịch lưu phiếu/báo cáo cùng khóa chống trùng (`UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung`) và `screening_jobs`. API chạy sàng lọc đồng bộ ngay sau lưu, và W05 phục hồi theo cùng khóa tác vụ + lease có phiên sở hữu (`phien_lease`); khóa chuyển hỗ trợ trên `case_sources` có unique ánh xạ tới `care_cases` trong cùng giao dịch. Không cam kết giao đúng một lần tới dịch vụ bên ngoài.
6. Giữ lịch sử phiên bản kế hoạch, căn cứ sàng lọc, nguồn trích dẫn, nhận việc độc quyền và đánh giá bác sĩ. Tóm tắt luôn truy được dữ liệu gốc qua `source_refs`.
7. Thời điểm lưu UTC; hiển thị Asia/Ho_Chi_Minh. Lịch lặp giữ múi giờ và giờ địa phương.

## Điểm mở trước triển khai

Quyền đóng từng mức cảnh báo; quyền tiếp nhận/tạo đợt ban đầu; người duyệt nguồn/quy tắc; ngưỡng sàng lọc và mất phản hồi; SLA; kênh thông báo ngoài ứng dụng; số đợt đồng thời; hành vi sau ngày dự kiến/kết thúc; tiêu chí hợp nhất báo cáo; nhà cung cấp AI và hạ tầng. Các sơ đồ không tự chốt các nội dung này.

## Liên hệ arc42

C1 cung cấp góc nhìn cho mục 3 (Context and Scope); C2/C3 cung cấp cấu trúc cho mục 5 (Building Block View). [DATA_FLOW.md](../DATA_FLOW.md) cung cấp đầu vào cho mục 6 (Runtime View). Bộ này chưa phải tài liệu arc42 đầy đủ, chưa gồm C4 Code hoặc sơ đồ deployment.

Tham khảo: [C4 chính thức](https://c4model.com/diagrams), [arc42 Building Block View](https://docs.arc42.org/section-5/), [bài viết người dùng cung cấp](https://dev.to/florianlenz/arc42-for-your-software-architecture-the-best-choice-for-sustainable-documentation-383p).

Thiết kế dữ liệu hiện hành (MVP Đồ án): **28 bảng (27 mới + 1 vector cũ)**; các lựa chọn cốt lõi ở [DB](../DATABASE_DESIGN.md#lựa-chọn-thiết-kế-cốt-lõi-mvp-đồ-án-28-bảng). Langfuse nhận trace AI, DB giữ audit nghiệp vụ. Cache theo ADR-001 vẫn giữ L1/L2 và alias promotion.

Quản lý tái khám ngoài phạm vi. Tiếp nhận sau tái khám tạo đợt nháp mới cùng bệnh nhân và gắn bác sĩ phụ trách, sau đó bác sĩ lập/duyệt kế hoạch mới; việc mở của đợt cũ vẫn theo quy trình xử lý/kết thúc đợt.
