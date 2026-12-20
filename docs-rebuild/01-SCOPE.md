# 01 — Phạm vi Aftercare-AI

> Cập nhật đã chốt ngày 29/11/2026 (bản rút gọn 18 bảng MVP Đồ án): hệ thống dùng **một đội điều dưỡng chung** và gắn **bác sĩ phụ trách trực tiếp trên từng đợt theo dõi (`care_episodes`)**. Quản lý ca trực 24/7 và bàn giao ca (`UC-SH-01` / `F-11`) được chuyển sang **Hướng phát triển sau đồ án** để tập trung nguồn lực vào lõi sàng lọc lâm sàng, quy tắc an toàn, guardrails và đánh giá. Quyền dựa trên vai trò (`benh_nhan`, `dieu_duong`, `bac_si`, `quan_tri_vien`) và phạm vi đợt theo dõi.

Ngày tổng hợp: 29/11/2026 (Asia/Ho_Chi_Minh).

Trạng thái: yêu cầu cho bản xây lại dựa trên phạm vi đã trao đổi; chưa phải hệ thống production hoặc quy trình lâm sàng đã thẩm định. Các mục ghi “đề xuất” hoặc “chưa chốt” không phải quyết định đã được duyệt.

## Bối cảnh và vấn đề

Đề tài xuất phát từ khó khăn theo dõi bệnh nhân sau xuất viện: không thực hiện đầy đủ hướng dẫn, quên tái khám và không nhận biết tình trạng cần liên hệ nhân viên y tế. Trong phạm vi này, Aftercare-AI tập trung vào **bệnh nhân hen suyễn sau xuất viện**, dùng dữ liệu mô phỏng để xây dựng và kiểm thử quy trình theo dõi.

Mục tiêu là kết nối kế hoạch của bác sĩ với việc thực hiện tại nhà và công việc của nhóm chăm sóc. Lưu được một phiếu check-in chưa đủ: trường hợp cần hỗ trợ phải được tiếp nhận, xử lý và theo dõi đến khi có kết quả.

## Người dùng và giá trị

- **Bệnh nhân:** xem kế hoạch, nhận nhắc thuốc, check-in, báo triệu chứng bằng form hoặc chat, hỏi đáp có nguồn.
- **Điều dưỡng:** theo dõi bệnh nhân trong danh sách chung của đội chăm sóc, tiếp nhận cảnh báo và yêu cầu liên hệ, xử lý, ghi hướng dẫn tiếp theo và chuyển bác sĩ khi cần quyết định chuyên môn.
- **Bác sĩ:** lập và xác nhận kế hoạch xuất viện (phụ trách đợt), đánh giá trường hợp được chuyển (`care_cases` trạng thái `CHO_BAC_SI`), quyết định điều trị, kết thúc hoặc gia hạn đợt theo dõi.
- **Quản trị viên:** quản lý tài khoản, phiên bản tài liệu RAG, bộ quy tắc và quyền truy cập; không mặc định có quyền quyết định chuyên môn hoặc đọc mọi hồ sơ.

Chỉ có **một vai trò điều dưỡng** thuộc đội điều dưỡng chung trong phạm vi MVP đồ án; chức năng phụ trách ca và bàn giao đổi ca được đưa vào hướng phát triển sau đồ án.

## Các thành phần và ranh giới trách nhiệm

| Thành phần | Trách nhiệm |
|---|---|
| Kế hoạch do bác sĩ xác nhận | Nguồn chính thức cho thuốc, hướng dẫn, lịch theo dõi của bệnh nhân. |
| Hệ thống quản lý và nhắc lịch | Kiểm tra quyền, lưu dữ liệu, tạo nhiệm vụ từ kế hoạch, nhắc và theo dõi trạng thái xử lý. |
| Bộ quy tắc sàng lọc được duyệt | Đánh giá dấu hiệu cần chú ý, xác định hành động và chuyển nhân viên y tế theo quy tắc. |
| AI Agent và chatbot | Tiếp nhận lời kể, hỏi thêm khi cần, tìm thông tin có nguồn, hỗ trợ tóm tắt và tổ chức nhiệm vụ trong giới hạn kế hoạch. |
| Nhân viên y tế | Xem xét thông tin, xác nhận xử lý, quyết định chuyên môn và chịu trách nhiệm với hành động của mình. |

AI không chẩn đoán, kê đơn, tự thay đổi thuốc hoặc tự quyết định kết thúc theo dõi. “Lập kế hoạch” của agent là tổ chức nhiệm vụ từ kế hoạch bác sĩ đã xác nhận, không tạo phác đồ điều trị mới.

## Phạm vi bệnh lý và mô hình theo dõi

Chỉ theo dõi hen suyễn sau xuất viện trong bản đầu. Không đưa nội dung chăm sóc vết mổ hoặc các bệnh khác từ sườn đề tài chung vào quy trình này. Phạm vi tuổi, điều kiện tham gia và các ngưỡng chuyên môn chưa chốt.

Mỗi đợt có kế hoạch phiên bản hóa, bác sĩ phụ trách đợt, thời gian dự kiến và lịch nhiệm vụ. Thời gian theo dõi, tần suất check-in lấy từ kế hoạch; không mặc định mọi bệnh nhân phải theo dõi đúng 14 ngày. Đề xuất giới hạn một đợt đang hoạt động trên mỗi bệnh nhân cần được chốt trước triển khai.

Đội điều dưỡng làm việc trên danh sách hồ sơ chung: hồ sơ mở vào danh sách chung, điều dưỡng nhận xử lý độc quyền, chuyển bác sĩ phụ trách đợt khi cần quyết định chuyên môn và đóng hồ sơ khi có bằng chứng hoàn tất. Các thời hạn phản hồi từng mức cảnh báo chưa chốt.

## Quy trình bản đầu

Bác sĩ phụ trách nhập kế hoạch có cấu trúc → lưu nháp và xác nhận → hệ thống tạo nhiệm vụ → bệnh nhân check-in/ghi nhận thuốc/báo triệu chứng/hỏi đáp → sàng lọc và chuyển khi cần → điều dưỡng xử lý hoặc chuyển bác sĩ → bác sĩ đánh giá/cập nhật kế hoạch → bác sĩ xác nhận kết thúc hoặc gia hạn.

Các lựa chọn đã thống nhất:

- Check-in bằng form hiện có; không bắt chat hỏi lần lượt.
- Báo triệu chứng bằng form hoặc chat; cùng luồng xử lý, không nhập lại dữ liệu đã đủ.
- Nhắc thuốc độc lập với check-in. Thiếu tick là chưa xác nhận, cho tick bù đúng lần dùng của ngày trước; không tạo cảnh báo bỏ thuốc chỉ vì thiếu tick.
- Bỏ lỡ một check-in được nhắc tự động. Mất phản hồi kéo dài có thể tạo yêu cầu liên hệ, không tự kết luận nguy cơ lâm sàng.
- Lịch tái khám ở mức tối thiểu (`UC-FU-01` / `F-13`, cập nhật 09/12/2026): mỗi đợt có một lịch hẹn sắp tới (giờ, nơi khám, dặn dò) do bác sĩ phụ trách đặt, đổi hoặc hủy; bệnh nhân được nhắc trước 3 ngày, 1 ngày và 2 giờ. Không xác nhận đi khám, không ghi kết quả khám, không kết nối hệ thống đặt lịch của bệnh viện. Sau tái khám nếu có chỉ định theo dõi tiếp, tạo đợt chăm sóc mới cho cùng bệnh nhân theo quy trình tiếp nhận/gắn bác sĩ phụ trách/duyệt kế hoạch; không tự đóng đợt cũ hoặc sao chép chỉ định.
- Hết thời gian dự kiến không tự đóng đợt. Bác sĩ xác nhận kết thúc hoặc gia hạn; kết thúc theo dõi không đồng nghĩa ngừng thuốc.

## Đầu ra đợt này

Bộ tài liệu phạm vi, chức năng, ma trận quyền, quy tắc nghiệp vụ và **10 use case cốt lõi** (MVP đồ án, tương ứng kiến trúc DB 18 bảng) cho bản xây lại. Có đối chiếu mã nguồn và kết quả kiểm thử chọn lọc để xác định phần có thể giữ lại. Đợt chỉnh tài liệu này không triển khai chức năng mới.

## Không làm và phân kỳ

| Giai đoạn | Phạm vi |
|---|---|
| Hiện tại | Chuẩn hóa yêu cầu, 10 use case và thiết kế 18 bảng MVP đồ án; đối chiếu phần mềm đang có. |
| MVP mục tiêu | Quy trình theo dõi hen hoàn chỉnh trên dữ liệu mô phỏng: bác sĩ xác nhận kế hoạch, các nhiệm vụ bệnh nhân, sàng lọc tự động, xử lý cảnh báo, đánh giá bác sĩ, lịch tái khám có nhắc hẹn và hỏi đáp RAG + Cache. |
| Hướng phát triển sau đồ án | Quản lý ca trực 24/7 và bàn giao ca (`UC-SH-01` / `F-11`), quản lý tái khám đầy đủ (xác nhận đi khám, kết quả khám, nhiều lịch hẹn, kết nối lịch bệnh viện), trích xuất giấy xuất viện, tích hợp hệ thống bệnh viện, thiết bị đo và kênh thông báo bổ sung. |
| Ngoài phạm vi bản đầu | Toàn bộ bệnh án bệnh viện, hệ thống đặt lịch khám đầy đủ, dữ liệu bệnh nhân thật, hỗ trợ nhiều bệnh lý. |
| Ngoài quyền của AI | Chẩn đoán, kê đơn, tự thay đổi điều trị, tự kết luận bệnh nhân ổn định hoặc tự đóng đợt theo dõi. |

### Phạm vi demo (chốt 04/12/2026)

Backend giữ đủ 4 vai trò và quy tắc quyền theo đợt; **bản demo** thu gọn để tập trung vào lõi AI:

| Vai trò | Trong demo |
|---|---|
| Bệnh nhân | Chat với trợ lý, check-in, xem kế hoạch. |
| Điều dưỡng | **Một** điều dưỡng (`dd_ha`): nhận, xử lý, đóng hồ sơ cảnh báo; xem tổng quan bệnh nhân. Không có phân công nhiều điều dưỡng. |
| Bác sĩ | **Một** bác sĩ (`bs_huy`), làm đúng lúc **xuất viện**: chọn/tạo hồ sơ, nhập chỉ số nền (giấy ra viện), ngưỡng sàng lọc (trong khoảng cho phép của `asthma_v1.yaml`), thuốc duy trì + cắt cơn, hướng dẫn vùng xanh/vàng/đỏ, giờ check-in → `POST /discharge` tạo đợt + kế hoạch **đã duyệt** + tài khoản bệnh nhân (mật khẩu tạm hiện một lần) trong **một giao dịch**. Ngoài ra quyết định các hồ sơ điều dưỡng chuyển lên. Ngưỡng do bác sĩ đặt; AI và bệnh nhân không đặt được. |
| Luồng demo | Bác sĩ xuất viện → bệnh nhân đăng nhập bằng mật khẩu tạm → check-in/chat → sàng lọc theo ngưỡng của bác sĩ → điều dưỡng nhận hồ sơ → (chuyển bác sĩ quyết định) → đóng hồ sơ. Kiểm thử E2E: `backend/tests/integration/test_discharge_e2e.py` (API) và `frontend/tests/ui/discharge-live.spec.js` (trình duyệt thật). |
| Quản trị viên | Quản lý tài khoản: tạo, khóa/mở khóa (có hiệu lực ngay vì mỗi request tra DB), gắn tài khoản với hồ sơ bệnh nhân. Không xem dữ liệu lâm sàng; không đổi vai trò. |

## Thành công và rủi ro

Thành công của bản thiết kế là truy vết được nhu cầu đến chức năng, use case và tiêu chí nghiệm thu; mô tả rõ cả luồng bình thường, thiếu dữ liệu, lỗi gửi và chuyển trách nhiệm. Khi triển khai, cần kiểm chứng toàn bộ quy trình, không coi việc có màn hình hoặc API là đã đạt yêu cầu.

Các rủi ro đã xác định: nhầm thiếu tick với bỏ thuốc; mặc định số đo như dữ liệu thật; cảnh báo không có người nhận; chatbot khớp từ khóa sai ngữ cảnh; câu trả lời có citation nhưng nguồn không hỗ trợ nội dung. Không dùng kết quả kiểm thử mô phỏng để khẳng định hiệu quả lâm sàng hoặc mức giảm tái nhập viện.

## Nguồn dữ liệu dự kiến

| Nguồn | Mục đích | Giới hạn |
|---|---|---|
| Hồ sơ và kế hoạch mô phỏng | Demo, kiểm thử; nguồn kế hoạch riêng đã được bác sĩ mô phỏng xác nhận. | Không phải hồ sơ người bệnh thật; không tự bổ sung phần còn thiếu. |
| Check-in và lời kể bệnh nhân | Theo dõi diễn biến, sàng lọc và hỗ trợ nhân viên y tế. | Là dữ liệu tự khai; chưa mặc nhiên được xác minh chuyên môn. |
| Ghi nhận của nhân viên y tế | Kết quả liên hệ, hướng dẫn tiếp theo, đánh giá và quyết định. | Có người ghi nhận, thời điểm và phạm vi trách nhiệm. |
| Tài liệu chăm sóc trong repo | Nền RAG hiện có gồm tài liệu Bộ Y tế và GINA 2023. | Chưa xác minh cập nhật chuyên môn trong đợt chuẩn hóa format này; phải quản lý nguồn và phiên bản được duyệt. |
| Tóm tắt AI | Giúp đọc nhanh diễn biến và nguồn liên quan. | Giữ liên kết dữ liệu gốc (`source_refs`), phân biệt với kết luận chuyên môn. |

## Các loại dữ liệu

Hồ sơ bệnh nhân; đợt theo dõi (kèm bác sĩ phụ trách và quyết định kết thúc/gia hạn); kế hoạch và phiên bản; nhiệm vụ thuốc/check-in; phản hồi (JSONB chuẩn hóa); báo cáo triệu chứng (JSONB chuẩn hóa); hội thoại và tin nhắn; cảnh báo/yêu cầu liên hệ; ghi nhận xử lý và đánh giá bác sĩ; tài liệu/rule phiên bản; cache truy vấn kiến thức chung; thông báo trong ứng dụng; nhật ký kiểm toán.

Mỗi lần tick bù gắn đúng nhiệm vụ ngày trước, lưu thời điểm xác nhận riêng. Mỗi thay đổi kế hoạch giữ phiên bản cũ; lịch tương lai áp dụng bản mới, lịch sử không bị ghi đè. Thời gian hiển thị theo Asia/Ho_Chi_Minh; lưu trữ chuẩn `timestamptz` (xem thiết kế DB 18 bảng).

## Fallback và an toàn dữ liệu

- Chưa đo hoặc chưa khai phải giữ là thiếu dữ liệu (`CHUA_DO` / `KHONG_CO_THIET_BI`), không thay bằng chỉ số bình thường hay `0`.
- Lưu/gửi/chuyển cảnh báo thất bại phải hiển thị đúng trạng thái, thử lại không tạo trùng.
- Dấu hiệu nguy hiểm theo quy tắc kích hoạt hướng dẫn liên hệ y tế/cấp cứu ngay, không chờ điều dưỡng nhận.
- Thiếu nguồn thì không tự suy đoán; mâu thuẫn nguồn và kế hoạch thì chuyển để nhân viên y tế làm rõ.
- Kiểm tra quyền phía máy chủ theo bệnh nhân, vai trò và đợt theo dõi; quản trị viên không mặc nhiên đọc toàn bộ hồ sơ.
- Thiết kế che định danh, lưu giữ, xóa và truy cập PHI cần hoàn thiện trước khi cân nhắc dữ liệu thật.

## Các điểm cần chốt trước triển khai

1. Quyền tạo/tiếp nhận đợt; quyền đóng cảnh báo theo mức giữa điều dưỡng và bác sĩ phụ trách.
2. Phạm vi tuổi, điều kiện tham gia, nội dung bắt buộc và quy tắc chuyên môn được duyệt.
3. Lịch check-in, số lần nhắc, ngưỡng mất phản hồi, thời hạn xử lý và ngưỡng đánh giá cache.
4. Số đợt được hoạt động đồng thời, hành vi trong lúc chờ kết thúc, sau kết thúc, tái nhập viện hoặc ngừng tham gia.
5. Tiêu chí hợp nhất báo cáo cùng vấn đề; sử dụng kế hoạch cá nhân làm bằng chứng cho chatbot.
6. Đặc tả quản trị tài khoản, gán bác sĩ phụ trách đợt, tài liệu và phiên bản quy tắc.

Tham chiếu: [Features](02-FEATURES.md), [Use cases](03-USE_CASES.md).
