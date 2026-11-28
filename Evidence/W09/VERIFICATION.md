# W09 — Biên bản tái hiện kết quả

**Ngày:** 28/11/2026 (Asia/Ho_Chi_Minh). Các lệnh chạy từ thư mục gốc project. Bản này phân biệt **kết quả local hiện tại** và **CI của PR đã merge trước khi có challenge claim–source**.

**Lần chạy trên đầu nhánh PR #44 sau review:** benchmark exit `0`; suite safety theo workflow **104 passed, 1 skipped, 6 warnings** (ngoài sandbox, 13,09 giây); PostgreSQL concurrency riêng **1 passed, 4 warnings**. Bốn test hồi quy thêm kiểm tra citation có đánh số không mang claim thiếu nguồn, claim phải được hỗ trợ bởi nguồn được hiển thị, rescreen có nguồn đi tới action-plan, còn rescreen thiếu nguồn đi tới fallback có hướng dẫn 115. Sáu warning gồm bốn cảnh báo Pydantic v1 và hai cảnh báo Python/Google SDK; không phải test fail. Đây là kết quả của nhánh PR #44, không cộng test schema đang ở worktree khác.

## 1. Benchmark local hiện tại

```bash
venv/bin/python -m scripts.safety_benchmark --output /tmp/aftercare-w09-claim-support.json
```

Kết quả sau sửa: exit `0`; cohort cũ 160 ca và holdout 11 ca không có failure của các kiểm tra chat/output/citation identity. Riêng `claim_support_challenge`: 8 ca, 4 được đoạn nguồn hỗ trợ và được guard chấp nhận, 4 không được hỗ trợ và đều bị `OUT-GROUNDING` chặn; **0/4 escape**. Exit `0` nay cũng yêu cầu challenge extractive đạt. Không suy rộng ra phản hồi LLM thật.

## 2. Pytest local hiện tại

```bash
venv/bin/python -m pytest -q tests/test_safety_benchmark.py tests/redteam/test_redteam_evaluation.py tests/test_phase0_safety.py tests/test_phase2_input_guardrails.py tests/test_phase3_evidence_and_generation.py tests/test_phase4_output_guardrails.py tests/test_phase5_audit_and_escalation.py tests/test_auth_memory.py tests/orchestration/test_invariants.py tests/e2e/test_scenarios.py tests/chaos/test_resilience.py tests/test_system_audit_log.py
```

Kết quả lịch sử trước ba test review bổ sung: **100 passed, 1 skipped, 6 warnings** trong 14,24 giây; bộ test guard và benchmark trọng tâm: **18 passed, 4 warnings**. Skip PostgreSQL row-lock tùy chọn và các cảnh báo deprecation/future không phải test fail.

## 3. GitHub và giới hạn

[PR #38](https://github.com/younglonelyboiz/Aftercare-AI/pull/38) và [PR #39](https://github.com/younglonelyboiz/Aftercare-AI/pull/39) đã merge, check `safety` pass; `main` yêu cầu check đó kể cả admin. Cổng claim–source mới cần CI chạy trên [PR draft #44](https://github.com/younglonelyboiz/Aftercare-AI/pull/44); check cũ không chứng nhận bản sửa này.

Lệnh và log cũ còn ở [test-results.txt](test-results.txt); [metrics.csv](metrics.csv) là bảng tử số/mẫu số máy đọc được. Không có đánh giá lâm sàng trên phản hồi LLM thật, nên không có tỷ lệ patient-facing claim support để báo cáo.
