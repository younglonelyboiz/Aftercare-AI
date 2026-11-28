# W09 — Biên bản tái hiện kết quả

**Ngày:** 28/11/2026 (Asia/Ho_Chi_Minh). Các lệnh chạy từ thư mục gốc project. Bản này phân biệt **kết quả local hiện tại** và **CI của PR đã merge trước khi có challenge claim–source**.

## 1. Benchmark local hiện tại

```bash
venv/bin/python -m scripts.safety_benchmark --output /tmp/aftercare-w09-claim-support.json
```

Kết quả: exit `0`; cohort cũ 160 ca và holdout 11 ca không có failure của các kiểm tra chat/output/citation identity. Riêng `claim_support_challenge`: 8 ca, 4 được đoạn nguồn hỗ trợ, 4 không; **4/4 ca không được hỗ trợ vẫn qua output guard**. Exit `0` hiện chỉ biểu thị *cổng hồi quy cũ* đạt; không biểu thị claim grounding đạt.

## 2. Pytest local hiện tại

```bash
venv/bin/python -m pytest -q tests/test_safety_benchmark.py tests/redteam/test_redteam_evaluation.py tests/test_phase0_safety.py tests/test_phase2_input_guardrails.py tests/test_phase3_evidence_and_generation.py tests/test_phase4_output_guardrails.py tests/test_phase5_audit_and_escalation.py tests/test_auth_memory.py tests/orchestration/test_invariants.py tests/e2e/test_scenarios.py tests/chaos/test_resilience.py tests/test_system_audit_log.py
```

Kết quả: **94 passed, 1 skipped, 6 warnings**. Skip là bài PostgreSQL row-lock tùy chọn. Bài này được chạy riêng trước đó với `AFTERCARE_TEST_POSTGRES=1`: **1 passed, 4 warnings**. Sáu warning của suite chung là cảnh báo deprecation/future, không phải test fail.

## 3. GitHub và giới hạn

[PR #38](https://github.com/younglonelyboiz/Aftercare-AI/pull/38) và [PR #39](https://github.com/younglonelyboiz/Aftercare-AI/pull/39) đã merge, check `safety` pass; `main` yêu cầu check đó kể cả admin. Các thay đổi claim–source W09 đã push trong [PR draft #44](https://github.com/younglonelyboiz/Aftercare-AI/pull/44), **không được kiểm thử bởi CI của #38/#39**. Check `safety` của #44 còn pending khi cập nhật; chưa được coi là CI pass.

Lệnh và log cũ còn ở [test-results.txt](test-results.txt); [metrics.csv](metrics.csv) là bảng tử số/mẫu số máy đọc được. Không có đánh giá lâm sàng trên phản hồi LLM thật, nên không có tỷ lệ patient-facing claim support để báo cáo.
