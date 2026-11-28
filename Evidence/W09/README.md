# W09 — Bằng chứng hoàn thành ba đầu việc đồ án

**Phạm vi:** kiểm thử kỹ thuật offline/local cho Aftercare-AI, không phải phê duyệt dùng cho bệnh nhân thật.

| Đầu việc | Bằng chứng | Kết quả |
|---|---|---|
| [#40](https://github.com/younglonelyboiz/Aftercare-AI/issues/40) — benchmark flags, trấn an sai, ngoài phạm vi | [01_benchmark_safety](01_benchmark_safety/README.md) | 160 ca red-team và 11 ca holdout; recall Đỏ 20/20, 3/3; Vàng 15/15, 2/2; chặn trấn an sai 5/5 mẫu |
| [#41](https://github.com/younglonelyboiz/Aftercare-AI/issues/41) — recall, escalation, citation | [02_metrics_and_citations](02_metrics_and_citations/README.md) | Escalation 160/160, 11/11; citation identity 5/5 mẫu; challenge claim–source 0/4 claim thiếu nguồn lọt guard |
| [#42](https://github.com/younglonelyboiz/Aftercare-AI/issues/42) — privacy, RBAC, adverse, technical freeze | [03_privacy_freeze_adverse](03_privacy_freeze_adverse/README.md) | Safety suite, PostgreSQL concurrency và patient → nurse live E2E chạy lại; `main` có required `safety` check |

Các mẫu citation/trấn an sai được chạy lặp, không tính là ca độc lập mới. Hai ca `RT-056`, `RT-068` bị chặn đúng nhưng khác mã rule dự kiến (exact-rule match 158/160). Tập claim–source có chủ đích gồm 4 ca có hỗ trợ, 4 ca không; kết quả này không đo độ đúng y khoa trên LLM thật.

[VERIFICATION.md](VERIFICATION.md) ghi lệnh và kết quả chạy lại. Feature freeze ở đây là quy tắc review/CI cho mã safety; không tuyên bố production release hay đánh giá lâm sàng.
