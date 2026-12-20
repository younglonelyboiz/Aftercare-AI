# Kiến trúc C4 — Aftercare-AI bản xây lại

Cập nhật 03/12/2026. Trạng thái: **thiết kế mục tiêu** cho MVP đồ án theo dõi hen sau xuất viện, dữ liệu mô phỏng, **trọng tâm là AI an toàn**.

| Mức | Tài liệu | Câu hỏi |
|---|---|---|
| C1 | [System Context](C1-SYSTEM-CONTEXT.md) | Ai dùng hệ thống, phụ thuộc bên ngoài nào? |
| C2 | [Container](C2-CONTAINER.md) | Ứng dụng, tiến trình và kho dữ liệu nào? |
| C3 | [Component](C3-COMPONENT.md) | API và worker chia module thế nào, pipeline AI ra sao? |
| C4 | [Code — pipeline AI](C4-CODE.md) | Lớp, interface và trình tự gọi trong pipeline AI? |

Sơ đồ dùng Mermaid flowchart với ngữ nghĩa C4. "Container" là đơn vị ứng dụng/lưu trữ, không nhất thiết là Docker container; "component" là module trong một container.

## Quyết định thiết kế

- **DB gọn 18 bảng** (17 mới + 1 vector cũ), xem [DATABASE_DESIGN.md](../DATABASE_DESIGN.md). Nghiệp vụ chỉ giữ mức đủ cho 10 use case; công sức dồn vào pipeline AI.
- Một đội điều dưỡng chung; bác sĩ phụ trách gắn trên `care_episodes`.
- React/Vite + FastAPI (một ứng dụng chia module) + worker Python cron. Không microservice.
- PostgreSQL cho nghiệp vụ và cache L2; kho vector `medical_knowledge_chunks` giữ nguyên, chỉ đọc; Redis cho cache L1 ([ADR-001](../decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md), mặc định tắt đến khi đạt gate).
- Agentic Plan Cache ([ADR-002](../decisions/ADR-002-AGENTIC-PLAN-CACHING.md)): cache mẫu kế hoạch các bước của agent, dùng được cho câu hỏi cá nhân vì template không chứa dữ liệu bệnh nhân; mặc định tắt đến khi đạt gate.
- Sàng lọc theo rules YAML có version, chạy đồng bộ; LLM chỉ trích xuất dữ liệu, không quyết định mức độ.
- Nhà cung cấp AI ngoài hệ thống, gọi qua một Model Gateway; Langfuse nhận trace.
- Thông báo trong ứng dụng (polling). Email/SMS/push là hướng phát triển.

## Nguyên tắc xuyên suốt

1. Chỉ bác sĩ phụ trách đợt được duyệt kế hoạch, đổi điều trị, kết thúc/gia hạn đợt.
2. AI hỗ trợ hiểu lời kể, hỏi đáp và tóm tắt; quy tắc tất định quyết định sàng lọc.
3. Quyền kiểm tra ở API theo vai trò, bệnh nhân và đợt; admin không mặc nhiên đọc hồ sơ.
4. Hướng dẫn khẩn không chờ LLM, DB hay nhân viên.
5. Chống trùng bằng khóa unique trên chính bảng dữ liệu; worker ghi `ON CONFLICT DO NOTHING`.
6. Trích dẫn lưu snapshot; tóm tắt AI luôn truy được nguồn qua `source_refs`.
7. Lưu UTC, hiển thị Asia/Ho_Chi_Minh.

## Điểm mở

Ngưỡng sàng lọc và mất phản hồi cụ thể; nhà cung cấp/model AI; hạ tầng triển khai; chính sách sau khi đợt kết thúc. Ca trực/bàn giao (`UC-SH-01`) và quản lý tái khám đầy đủ (xác nhận đi khám, kết quả khám) thuộc Hướng phát triển.

## Liên hệ arc42

C1 → mục 3 (Context and Scope); C2/C3 → mục 5 (Building Block View); [DATA_FLOW.md](../DATA_FLOW.md) → mục 6 (Runtime View). C4 Code chỉ vẽ cho pipeline AI. Cấu trúc thư mục mã nguồn ánh xạ từ C3 ở [04-BACKEND-STRUCTURE.md](../04-BACKEND-STRUCTURE.md). Chưa có sơ đồ deployment.
