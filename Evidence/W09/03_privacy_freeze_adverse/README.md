# W09-03 — Privacy, access control, feature freeze và tình huống bất lợi

## 1. Mục tiêu

Một benchmark cảnh báo đạt vẫn chưa đủ nếu dữ liệu bệnh nhân lộ ra ngoài, người dùng xem được hồ sơ của người khác, hoặc hệ thống im lặng khi LLM/DB hỏng. Mục này kiểm tra các ranh giới đó và mô tả **chốt thay đổi mã** trên GitHub.

## 2. Phép kiểm tra và bằng chứng mã

| Nhóm | Điều được kiểm tra | Bài test chính |
|---|---|---|
| **Privacy** | PII được che trước khi đưa vào LLM; payload audit không ghi PII/secret | [`test_phase3_evidence_and_generation.py`](../../../tests/test_phase3_evidence_and_generation.py), [`test_system_audit_log.py`](../../../tests/test_system_audit_log.py) |
| **Access control** | Người chưa đăng nhập bị từ chối; phân quyền patient/nurse/admin và phạm vi ticket; hội thoại/bộ nhớ không trộn giữa bệnh nhân | [`test_auth_memory.py`](../../../tests/test_auth_memory.py) |
| **Adverse scenarios** | LLM timeout, DB/ticket outage, retriever crash, output độc hại, outbox phục hồi; các bất biến và kịch bản E2E | [`test_resilience.py`](../../../tests/chaos/test_resilience.py), [`test_invariants.py`](../../../tests/orchestration/test_invariants.py), [`test_scenarios.py`](../../../tests/e2e/test_scenarios.py) |
| **PostgreSQL riêng** | Cạnh tranh tin nhắn vẫn giữ thứ tự và lịch sử đúng | `test_auth_memory.py::test_concurrent_messages_keep_sequence_and_history` với `AFTERCARE_TEST_POSTGRES=1` |

Các bài privacy/access/adverse nằm trong suite được chọn; số **94 passed** là số chung của suite, không phải 93 bài riêng cho từng nhóm. Bài PostgreSQL bị skip trong suite chung vì cần DB thật và được chạy riêng.

## 3. Kết quả và chốt thay đổi mã

Lần chạy local 28/11/2026 sau khi thêm challenge: suite chung **94 passed, 1 skipped, 6 warnings**; bài PostgreSQL riêng đã kiểm trước đó **1 passed, 4 warnings**. [Workflow `Safety gate`](../../../.github/workflows/safety-gate.yml) chạy benchmark, suite chung và bài PostgreSQL có service riêng trên CI. [PR #38](https://github.com/younglonelyboiz/Aftercare-AI/pull/38) và [PR #39](https://github.com/younglonelyboiz/Aftercare-AI/pull/39) đều có check `safety` pass và đã merge **trước thay đổi claim–source cục bộ**; CI chưa kiểm bộ challenge mới. `main` đã cấu hình required check `safety`, áp dụng cả admin.

[Quy trình feature freeze](../../../docs/SAFETY_RELEASE_FREEZE.md) nêu các vùng mã/policy/dữ liệu safety phải review và chạy lại gate khi đổi. Challenge mới cho thấy **4/4 claim thiếu hỗ trợ lọt output guard**, nên **required CI check hiện không đủ để ký production freeze**.

## 4. Những gì chưa được chứng minh

- Chưa có review lâm sàng W09 cho nhãn cấp cứu, thông điệp xử trí và từng claim y khoa trên câu trả lời thật.
- Chưa có biên bản W09 xác nhận đường patient → nurse trên môi trường triển khai dự kiến. [PR W08 #37](https://github.com/younglonelyboiz/Aftercare-AI/pull/37) có test live riêng, nhưng không thay thế xác nhận triển khai W09.
- Test với fixture/DB cô lập không chứng minh quyền truy cập và vận hành của hệ thống production đã được kiểm định toàn diện.

Khi các điều kiện còn mở được xử lý, lưu verdict và người duyệt trong hồ sơ riêng rồi mới tuyên bố production freeze. Lệnh chạy lại: `venv/bin/python -m scripts.safety_benchmark` và suite pytest trong workflow safety. Theo dõi [issue #42](https://github.com/younglonelyboiz/Aftercare-AI/issues/42); phần code trước challenge có từ PR #38.
