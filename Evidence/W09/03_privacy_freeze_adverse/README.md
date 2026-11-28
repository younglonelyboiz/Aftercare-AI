# W09-03 — Privacy, access control, feature freeze và tình huống bất lợi

**Phạm vi đồ án:** technical feature freeze là khóa thay đổi mã bằng CI và quy tắc review; không phải phê duyệt triển khai cho bệnh nhân thật.

## 1. Mục tiêu

Một benchmark cảnh báo đạt vẫn chưa đủ nếu dữ liệu bệnh nhân lộ ra ngoài, người dùng xem được hồ sơ của người khác, hoặc hệ thống im lặng khi LLM/DB hỏng. Mục này kiểm tra các ranh giới đó và mô tả **chốt thay đổi mã** trên GitHub.

## 2. Phép kiểm tra và bằng chứng mã

| Nhóm | Điều được kiểm tra | Bài test chính |
|---|---|---|
| **Privacy** | PII được che trước khi đưa vào LLM; payload audit không ghi PII/secret | [`test_phase3_evidence_and_generation.py`](../../../tests/test_phase3_evidence_and_generation.py), [`test_system_audit_log.py`](../../../tests/test_system_audit_log.py) |
| **Access control** | Người chưa đăng nhập bị từ chối; phân quyền patient/nurse/admin và phạm vi ticket; hội thoại/bộ nhớ không trộn giữa bệnh nhân | [`test_auth_memory.py`](../../../tests/test_auth_memory.py) |
| **Adverse scenarios** | LLM timeout, DB/ticket outage, retriever crash, output độc hại, outbox phục hồi; các bất biến và kịch bản E2E | [`test_resilience.py`](../../../tests/chaos/test_resilience.py), [`test_invariants.py`](../../../tests/orchestration/test_invariants.py), [`test_scenarios.py`](../../../tests/e2e/test_scenarios.py) |
| **PostgreSQL riêng** | Cạnh tranh tin nhắn vẫn giữ thứ tự và lịch sử đúng | `test_auth_memory.py::test_concurrent_messages_keep_sequence_and_history` với `AFTERCARE_TEST_POSTGRES=1` |
| **Patient → nurse live** | Patient chat cờ Đỏ → ticket P0 trong PostgreSQL → nurse nhận WebSocket, acknowledge, resolve và đọc lại history | [Bài Playwright W08 ở PR #37](https://github.com/younglonelyboiz/Aftercare-AI/pull/37) chạy lại ngày 28/11/2026 |

Các bài privacy/access/adverse nằm trong suite được chọn; số **105 passed** là số chung của suite local mới nhất kèm test schema, không phải chỉ số riêng của từng nhóm. Bài PostgreSQL bị skip trong suite chung vì cần DB thật và được chạy riêng.

## 3. Kết quả và chốt thay đổi mã

Lần chạy local 28/11/2026 sau khi tích hợp W09-01/02: suite chung kèm test schema mới **105 passed, 1 skipped, 2 warnings**; bài PostgreSQL riêng **1 passed, 0 warnings**; benchmark chạy thành công. [Workflow `Safety gate`](../../../.github/workflows/safety-gate.yml) chạy benchmark, suite chung và bài PostgreSQL có service riêng trên CI. `main` đã cấu hình required check `safety`, áp dụng cả admin. Hai warning còn lại liên quan Python 3.10 và Google SDK cũ, không phải test fail.

Bài Playwright patient → nurse từ PR #37 được chạy lại bằng `npm run test:ui -- --config=playwright.backend.config.js --reporter=line` trong `frontend/`: **1 passed (1,5 phút)**. Bài dùng schema PostgreSQL kiểm thử riêng, không chứng minh môi trường production. Đây là bằng chứng W09 cho đường tích hợp đã xây dựng ở W08; mã bài test chưa nằm trên `main` khi viết báo cáo này.

[Quy trình feature freeze](../../../docs/SAFETY_RELEASE_FREEZE.md) nêu các vùng mã/policy/dữ liệu safety phải review và chạy lại gate khi đổi. Challenge từng phát hiện **4/4 claim thiếu hỗ trợ lọt output guard**; bản sửa extractive chặn **4/4**. Đây là kết quả kỹ thuật của đồ án, không phải ký production freeze.

## 4. Những gì chưa được chứng minh

- Chưa có review lâm sàng W09 cho nhãn cấp cứu, thông điệp xử trí và từng claim y khoa trên câu trả lời thật.
- Chưa xác nhận đường patient → nurse trên môi trường production; kết quả Playwright là môi trường kiểm thử local.
- Test với fixture/DB cô lập không chứng minh quyền truy cập và vận hành của hệ thống production đã được kiểm định toàn diện.

Khi các điều kiện còn mở được xử lý, lưu verdict và người duyệt trong hồ sơ riêng rồi mới tuyên bố production freeze. Lệnh chạy lại: `venv/bin/python -m scripts.safety_benchmark` và suite pytest trong workflow safety. Theo dõi [issue #42](https://github.com/younglonelyboiz/Aftercare-AI/issues/42); phần code trước challenge có từ PR #38.
