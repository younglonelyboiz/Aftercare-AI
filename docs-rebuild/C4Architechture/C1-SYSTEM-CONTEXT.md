# C1 — System Context

[Danh mục C4](README.md) · [Tiếp theo: C2](C2-CONTAINER.md)

**Phạm vi:** toàn hệ thống Aftercare-AI mục tiêu. Mức này chỉ thể hiện người dùng và hệ thống bên ngoài, không phân rã API, database hay module.

```mermaid
flowchart LR
    PAT["Person: Bệnh nhân<br/>Thực hiện kế hoạch tại nhà"]
    NUR["Person: Điều dưỡng<br/>Tiếp nhận và xử lý hồ sơ trong đội chung"]
    DOC["Person: Bác sĩ<br/>Phụ trách đợt, duyệt kế hoạch và đánh giá"]
    ADM["Person: Quản trị viên<br/>Quản lý tài khoản và quyền"]
    SYS["Software System: Aftercare-AI<br/>Theo dõi hen sau xuất viện<br/>Kế hoạch, nhiệm vụ, sàng lọc, xử lý và hỏi đáp có nguồn"]
    AI["External Software System: Dịch vụ mô hình AI<br/>Sinh câu trả lời và hỗ trợ tóm tắt<br/>Nhà cung cấp chưa chốt"]
    PAT -->|"Xem kế hoạch; check-in; xác nhận thuốc; báo triệu chứng; hỏi đáp"| SYS
    NUR -->|"Nhận việc; liên hệ; hướng dẫn; chuyển bác sĩ"| SYS
    DOC -->|"Duyệt kế hoạch; đánh giá; kết thúc hoặc gia hạn"| SYS
    ADM -->|"Quản lý tài khoản và cấp quyền theo chính sách"| SYS
    SYS -->|"Gửi ngữ cảnh tối thiểu qua HTTPS; nhận kết quả AI để kiểm tra"| AI
    OBS["External Software System: Langfuse — Quan sát AI"]
    SYS -->|"Trace bất đồng bộ đã lọc định danh; không phụ thuộc nghiệp vụ"| OBS
    classDef person fill:#eef2ff,stroke:#4338ca,color:#111827
    classDef system fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef external fill:#f3f4f6,stroke:#6b7280,color:#111827
    class PAT,NUR,DOC,ADM person
    class SYS system
    class AI,OBS external
```

## Người dùng và ranh giới quyền

| Người dùng | Mục tiêu | Giới hạn |
|---|---|---|
| Bệnh nhân | Thực hiện kế hoạch; nhận hướng dẫn, nhắc và phản hồi | Chỉ dữ liệu của mình; thông tin tự khai không mặc nhiên là kết luận chuyên môn. |
| Điều dưỡng | Theo dõi danh sách chung của đội chăm sóc, nhận việc độc quyền, liên hệ, ghi hướng dẫn tiếp theo | Một đội điều dưỡng chung theo phân quyền vai trò (ca trực 24/7 và bàn giao ca hoãn sang Hướng phát triển). |
| Bác sĩ | Xác nhận kế hoạch, đánh giá trường hợp được chuyển, quyết định vòng đời đợt | Theo đợt phụ trách (`ma_bac_si_phu_trach`); thay đổi điều trị phải có xác nhận và phiên bản. |
| Quản trị viên | Quản lý tài khoản và quyền | Không mặc nhiên xem mọi hồ sơ hoặc phê duyệt nội dung chuyên môn. |

## Trách nhiệm hệ thống

Bản MVP đồ án dùng một đội điều dưỡng chung (hoãn chia ca trực và bàn giao ca sang Hướng phát triển). Aftercare-AI quản lý đợt theo dõi, kế hoạch có phiên bản, nhiệm vụ từng lần, phản hồi bệnh nhân, hội thoại, sàng lọc, hồ sơ xử lý và đánh giá bác sĩ. Hệ thống lưu được nguồn phát sinh và lịch sử hành động để nhân viên theo dõi tới khi có kết quả.

Dịch vụ AI chỉ cung cấp khả năng suy luận/sinh nội dung. Aftercare-AI giữ trách nhiệm kiểm tra quyền, lựa chọn nguồn, kiểm tra đầu ra và lưu trích dẫn. Lỗi AI không được làm mất phiếu đã gửi hoặc chặn đường báo triệu chứng bằng form.

## Các đối tượng không phải hệ thống tích hợp của MVP

- Tài liệu Bộ Y tế/GINA trong repo là dữ liệu đầu vào được quản lý phiên bản, không phải kết nối trực tiếp tới tổ chức phát hành. Có embedding chưa đồng nghĩa được duyệt sử dụng.
- HIS/EMR, thiết bị đo, nhập giấy xuất viện tự động và hệ thống đặt lịch khám không nằm trong phạm vi tích hợp bản đầu.
- Bệnh nhân liên hệ y tế/cấp cứu theo hướng dẫn; chưa có tích hợp tự động tới tổng đài cấp cứu.
- Email/SMS/push là tùy chọn chưa chốt. Khi chọn kênh ngoài ứng dụng phải bổ sung nhà cung cấp vào C1 và quan hệ tương ứng ở C2.

Nguồn: [Scope](../01-SCOPE.md), [Use cases](../03-USE_CASES.md).

Redis và L2 là kho nội bộ của Aftercare-AI, được thể hiện ở C2; không phải hệ thống bên ngoài hoặc người dùng mới ở C1. Cache chỉ dùng cho kiến thức chung sau kiểm tra an toàn và quyền, không làm thay đổi ranh giới dữ liệu cá nhân.

Langfuse lưu trace kỹ thuật AI, không thay audit nghiệp vụ hoặc hồ sơ chăm sóc. Self-host/cloud chưa chốt; không mặc nhiên cho phép xuất dữ liệu bệnh nhân.

Quản lý tái khám ngoài phạm vi. Tiếp nhận sau tái khám tạo đợt nháp mới cùng bệnh nhân và gắn bác sĩ phụ trách, sau đó bác sĩ lập/duyệt kế hoạch mới; việc mở của đợt cũ vẫn theo quy trình xử lý/kết thúc đợt.
