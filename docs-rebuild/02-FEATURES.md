# 02 — Chức năng và functional mind map

> Cập nhật đã chốt ngày 29/11/2026 (bản 18 bảng MVP Đồ án): giữ **một đội điều dưỡng chung** và **bác sĩ phụ trách trực tiếp trên đợt theo dõi**; tạm hoãn phần ca trực 24/7 và bàn giao ca (`F-11` / `UC-SH-01`) sang **Hướng phát triển sau đồ án**. `F-13` (`UC-FU-01`) được đưa lại vào MVP ở mức tối thiểu ngày 09/12/2026. Quyền dựa trên vai trò và phạm vi đợt theo dõi.

Trạng thái: năng lực mục tiêu của bản xây lại 18 bảng, đối chiếu mã nguồn đã đọc ngày 29/11/2026. “Có trong code” không đồng nghĩa đã kiểm thử đầy đủ. Các mục “chưa thấy” chỉ phản ánh phạm vi đã kiểm tra.

## Sơ đồ chức năng

```mermaid
flowchart TB
    ROOT["Aftercare-AI — Theo dõi hen sau xuất viện"]
    ROOT --> PLAN["Kế hoạch và đợt theo dõi"]
    PLAN --> P1["Nhập, xác nhận, lưu phiên bản"]
    PLAN --> P2["Kết thúc hoặc gia hạn"]
    ROOT --> PATIENT["Bệnh nhân"]
    PATIENT --> P3["Xem kế hoạch và lịch sử"]
    PATIENT --> P4["Check-in bằng form"]
    PATIENT --> P5["Nhắc thuốc, tick bù"]
    ROOT --> AI["AI và sàng lọc"]
    AI --> P6["Hỏi đáp có nguồn và Cache"]
    AI --> P7["Báo triệu chứng: form hoặc chat"]
    AI --> P8["Sàng lọc, chuyển cảnh báo, tóm tắt"]
    ROOT --> TEAM["Đội chăm sóc chung"]
    TEAM --> P9["Điều dưỡng nhận và xử lý"]
    TEAM --> P10["Bác sĩ đánh giá và quyết định"]
    TEAM --> P11["Theo dõi mất phản hồi"]
    ROOT --> ADMIN["Quản trị và kiểm soát"]
    ADMIN --> P12["Tài khoản, phân quyền, nhật ký"]
    ADMIN --> P13["Nguồn, cache và phiên bản quy tắc"]
```

## Danh mục chức năng

| ID | Năng lực | MVP mục tiêu (18 bảng) | Hiện trạng đã đối chiếu |
|---|---|---|---|
| F-01 | Định danh, hồ sơ và quyền truy cập | Bốn vai trò; phạm vi bệnh nhân và đợt theo dõi | Có xác thực, quyền bệnh nhân/nhân viên và quản trị; cần đồng bộ ràng buộc đợt theo dõi mới. |
| F-02 | Lập và xác nhận kế hoạch xuất viện | Form bác sĩ, nháp, kích hoạt, phiên bản bất biến | Có API và giao diện cập nhật; quyền nhân viên chung chưa khớp luồng bác sĩ phụ trách xác nhận. |
| F-03 | Xem kế hoạch và diễn biến | Kế hoạch hiện hành, lịch sử check-in, nguồn dữ liệu | Có màn hình kế hoạch và lịch sử; cần gắn rõ đợt và phiên bản theo yêu cầu mới. |
| F-04 | Check-in theo lịch | Form (`answers` JSONB kiểm định Pydantic), tách `CHUA_DO`/`0`, chống gửi trùng | Có form và API lưu; còn mặc định số đo, xác nhận thuốc và xử lý thiếu SpO₂ cần chỉnh. |
| F-05 | Nhắc thuốc và tick bù | Nhắc theo lịch; thiếu tick không tự báo điều dưỡng; mỗi thuốc có ngày bắt đầu và ngày kết thúc (`tu_ngay`/`den_ngay`) | Có nhắc và ghi nhận hành động. Ngoài khoảng `tu_ngay`/`den_ngay` thì không nhắc và API từ chối ghi liều; form xuất viện nhập được hai ngày này cho từng thuốc, kể cả thuốc uống đợt ngắn. |
| F-06 | Báo triệu chứng | Form hoặc chat (`findings` JSONB) dùng chung quy trình | Chat có sàng lọc và chuyển cảnh báo; chưa xác nhận báo cáo có cấu trúc và liên kết tin nhắn đầy đủ. |
| F-07 | Chatbot hỏi đáp có nguồn | Kế hoạch cá nhân + tài liệu được duyệt + Two-Layer Cache; hỏi thêm khi cần | Có RAG, citation, xem trang nguồn, ngữ cảnh và bộ nhớ; cần sửa ngữ cảnh sàng lọc, cổng bằng chứng và thêm cache ADR-001. |
| F-08 | Sàng lọc và tạo cảnh báo | Quy tắc được duyệt, lý do, dữ liệu gốc, hướng dẫn khẩn | Có nhánh tạo cảnh báo từ chat/check-in; cần đối chiếu tính nhất quán với nghiệp vụ mới. |
| F-09 | Điều dưỡng nhận và xử lý | Danh sách chung của đội điều dưỡng, nhận độc quyền, theo dõi việc tiếp theo, chuyển bác sĩ | Có tổng quan, API nhận/đóng và lịch sử; cần bổ sung nguồn hồ sơ, quyết định bác sĩ và hướng dẫn tiếp theo trên `care_cases`. |
| F-10 | Bác sĩ đánh giá và cập nhật | Quyết định có người xác nhận (`care_cases.quyet_dinh_bac_si`), phiên bản kế hoạch mới, việc tiếp theo | Chưa thấy luồng bác sĩ riêng đáp ứng đầy đủ trong phần đã đọc. |
| F-12 | Theo dõi mất phản hồi | Nhắc tự động (`notifications`); kéo dài thì tạo `care_cases` yêu cầu liên hệ | Có worker bỏ lỡ theo dõi; phải rà lại ngưỡng và cách phân loại theo quyết định mới. |
| F-13 | Lịch tái khám và nhắc hẹn | Một lịch hẹn sắp tới trên `care_episodes` (giờ, nơi khám, dặn dò); bác sĩ phụ trách đặt/đổi/hủy, đổi hoặc hủy cần lý do; nhắc trước 3 ngày, 1 ngày, 2 giờ qua `notifications` | Có API `PUT /episodes/{ma_dot}/follow-up`, `POST /episodes/{ma_dot}/follow-up/cancel`, nhắc trong W01, giao diện bác sĩ và bệnh nhân; có test tích hợp. Không có xác nhận đi khám. |
| F-14 | Kết thúc/gia hạn đợt | Bác sĩ phụ trách xác nhận trên `care_episodes` + `care_events`, bảo toàn lịch sử | Chưa xác minh có đầy đủ vòng đời đợt và xử lý nhiệm vụ tương lai. |
| F-15 | Tóm tắt cho nhân viên y tế | Dữ liệu gốc (`source_refs` JSONB), phân biệt tự khai/đã xác nhận, người dùng kiểm tra | Có hiển thị thông tin và bộ nhớ chat; chưa xác minh tóm tắt lâm sàng có kiểm chứng theo yêu cầu mới. |
| F-16 | Nhật ký, nguồn và quy tắc | Truy vết thay đổi, nguồn/phiên bản, cache và quyền truy cập | Có audit và guardrails; quản trị phê duyệt nguồn/quy tắc chưa đặc tả chi tiết. |

> **Chức năng hoãn sang Hướng phát triển (giữ nguyên mã để không đánh số lại):**
> - **F-11 (Ca trực 24/7 và bàn giao ca):** thay bằng một đội điều dưỡng chung trong MVP 18 bảng.

## Phụ thuộc và truy vết

| Nhóm năng lực | Use case chính | Phụ thuộc |
|---|---|---|
| F-02 | UC-CP-01 | F-01; gắn bác sĩ phụ trách đợt và nguồn/rule được duyệt. |
| F-03, F-04 | UC-CI-01 | Kế hoạch kích hoạt; F-08 cho sàng lọc/cảnh báo. |
| F-05 | UC-RM-01 | F-02; cùng nhiệm vụ thuốc khi xác nhận từ check-in hoặc thông báo. |
| F-06 | UC-SY-01 | F-07 cho kênh chat; F-08 và F-09 cho trường hợp cần xử lý. |
| F-07 | UC-QA-01 | Kế hoạch hiện hành, nguồn hợp lệ, cache ADR-001, quyền truy cập và bộ nhớ đúng phạm vi. |
| F-08, F-09 | UC-AL-01 | Check-in/báo triệu chứng; đội điều dưỡng chung và bác sĩ phụ trách. |
| F-10 | UC-DR-01 | Thông tin chuyển từ điều dưỡng; F-02 nếu cần đổi kế hoạch. |
| F-12 | UC-NR-01 | Lịch check-in, lịch sử phản hồi và trạng thái phát hành `notifications`; không suy ra từ thiếu tick thuốc. |
| F-13 | UC-FU-01 | Đợt đang theo dõi, bác sĩ phụ trách, W01 và `notifications`. |
| F-14 | UC-EP-01 | Tổng hợp diễn biến, rà công việc mở và bác sĩ phụ trách xác nhận. |
| F-15, F-16 | Xuyên suốt | Nguồn, phân quyền, phiên bản và dấu vết hành động (`care_events`). |

F-01 và quản trị trong F-16 mới được xác định ở mức năng lực; cần đặc tả chi tiết sau, không coi **10 use case** là danh sách đã bao phủ toàn bộ quản trị.

## Chatbot giữ lại và phần cần hoàn thiện

Giữ kiến trúc chatbot hiện có: truy xuất kết hợp từ khóa/vector, xếp hạng lại, kiểm tra bằng chứng, nguồn có trang, kế hoạch hiện hành, bộ nhớ, sàng lọc trước LLM, guardrails và nhánh chuyển cảnh báo.

Các khoảng trống đã quan sát:

1. Bộ sàng lọc khớp từ khóa trả vùng đỏ cho cả câu hỏi kiến thức “Khi nào người bị hen cần gọi cấp cứu?” và câu phủ định “Tôi không bị tím tái, chỉ muốn hỏi cách vệ sinh buồng đệm.”
2. Cổng `is_extractively_grounded` yêu cầu câu đầu ra trùng câu trong đoạn nguồn; chưa chấp nhận kế hoạch cá nhân như bằng chứng riêng. Có nạp kế hoạch vào ngữ cảnh chưa chứng minh trả lời được câu hỏi cá nhân.
3. Cảnh báo chat lưu đoạn trích và lý do; chưa thấy liên kết trực tiếp ID tin nhắn/hội thoại và báo cáo triệu chứng có cấu trúc trong luồng đã đọc.

**Bằng chứng kiểm thử từ lần đối chiếu trước khi đổi format:** 16 test đạt ở screener/output guard; 15 đạt và 1 thất bại ở benchmark cùng test luồng RAG bình thường. Test thất bại bị `OUT-GROUNDING` chặn. Lượt chạy rộng hơn bị dừng trước khi hoàn tất; chưa đánh giá lại LLM thật. Đây không phải số liệu chất lượng lâm sàng hay kết quả chạy mới trong đợt chỉnh tài liệu.

Mã nguồn tham chiếu: [form check-in](../frontend/src/components/Patient/PatientCheckinForm.jsx), [API chat](../backend/app/api/v1/endpoints/chat.py), [ngữ cảnh bệnh nhân](../backend/app/services/patient_context.py), [sàng lọc](../backend/app/clinical_agents/screener/symptom_screener.py), [kiểm tra nguồn](../backend/app/guardrails/claim_grounding.py).

Tham chiếu: [Scope](01-SCOPE.md), [Use cases](03-USE_CASES.md).

F-11 (ca trực và bàn giao ca) được đưa sang **Hướng phát triển sau đồ án** theo quyết định rút gọn MVP 18 bảng; giữ mã trống để không đổi ID các chức năng còn lại. F-13 chỉ gồm lịch hẹn và nhắc hẹn, lưu bằng ba cột trên `care_episodes` nên không thêm bảng. Sau tái khám cần theo dõi tiếp thì dùng luồng tạo đợt mới và kế hoạch mới.
