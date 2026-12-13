# Kế hoạch thực thi TEMPLATE và ACTION

**Goal:** Thực thi độc lập bốn template, thẻ tick thuốc và bốn navigate; đo offline.
**Spec:** `docs/HANDOFF_TEMPLATE_ACTION_CODEX.md` (thiết kế và phạm vi do người dùng cung cấp).
**Architecture:** Hàm thuần tính theo `now` có tz; lớp chạy đọc qua ToolRegistry, gom evidence, fallback đóng. Tool đọc đợt mới nằm trong package executors và gọi public service đã kiểm quyền `get_episode`.
**Tech Stack:** Python, dataclass, tool/Pydantic hiện có, pytest; không thêm dependency.

## Ràng buộc
Chỉ thêm package mới trong backend/src; không tích hợp orchestrator/frontend, không gọi API/LLM, không ghi DB; không sửa kết quả/dataset cũ; không commit/push.

## Các bước
- [x] Viết khoảng 40 ca tổng hợp, expected bằng tay trước implementation.
- [x] Thêm types.py, medication.py, follow_up.py, navigate.py, registry.py, __init__.py; public entry `execute(code, ctx, ma_dot, now, tools=None)`.
- [x] Thêm unit test ranh giới giờ, log trùng, fallback, quyền tool, payload và câu nguồn.
- [x] Thêm runner đo exact data, fallback, số ngoài data, Wilson và latency; ghi file độc quyền.
- [x] Chạy toàn bộ tests/modules/assistant và eval; báo cáo kết quả và giới hạn.

## Trọng tâm kiểm tra
- 60 phút qua nửa đêm chỉ lấy slot hôm nay; UTC đổi ngày địa phương.
- Log kiểu date thật lẫn chuỗi JSON; nhiều slot/log trùng chỉ tính một lần.
- Forbidden thật của service (khác ToolPermissionError trong handoff) vẫn là permission.
- Thuốc khi cần lọc thời hạn, không bị báo thiếu; câu mô tả giữ render_plan nguyên văn.
- Tái khám không phụ thuộc kế hoạch; action đợt kết thúc ưu tiên episode_ended trước no_plan.
