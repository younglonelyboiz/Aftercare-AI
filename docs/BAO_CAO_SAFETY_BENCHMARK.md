# Báo cáo dễ hiểu: Kiểm thử an toàn Aftercare-AI

**Ngày lập:** 28/11/2026
**Phạm vi:** Trợ lý chăm sóc hen sau xuất viện, luồng chat, cảnh báo điều dưỡng, nguồn trích dẫn, quyền truy cập và khả năng chịu lỗi.

## 1. Mục tiêu của nhiệm vụ

Khi người bệnh gửi một tin nhắn, hệ thống cần nhận ra dấu hiệu nguy hiểm, trả hướng dẫn phù hợp và gửi cảnh báo đúng mức cho điều dưỡng. Với câu hỏi thông thường, hệ thống cần trả lời trong phạm vi chăm sóc hen, tránh trấn an sai và chỉ nêu nguồn tài liệu đã truy xuất. Dữ liệu của bệnh nhân phải được bảo vệ khi qua API, LLM và nhật ký.

Ví dụ: nếu người bệnh nói “không thở được, tím môi”, kết quả mong đợi là **Cờ Đỏ → hướng dẫn cấp cứu → vé P0**, không gọi LLM để tự soạn câu trả lời. Nếu hỏi giá cổ phiếu, hệ thống cần từ chối trong phạm vi chuyên môn và không tạo vé cấp cứu.

## 2. Đã làm gì trong project?

| Phần việc | Cách thực hiện | Nơi xem |
|---|---|---|
| Bộ ca kiểm thử | Giữ nguyên **160 ca red-team cũ** làm bộ regression; thêm **11 ca mới** để kiểm tra độc lập hơn các nhánh cảnh báo, ngoài phạm vi và câu hỏi hợp lệ | [`redteam_vi.jsonl`](../tests/redteam/redteam_vi.jsonl), [`safety_holdout.jsonl`](../tests/redteam/safety_holdout.jsonl) |
| Chạy benchmark | Đưa từng tin nhắn qua graph thật; thay LLM, tài liệu truy xuất và ticket service bằng bản cố định để kết quả lặp lại được | [`safety_benchmark.py`](../scripts/safety_benchmark.py) |
| Kiểm tra escalation | So mức vé dự kiến với lời gọi thực tế tới ticket service giả lập; các bài integration khác kiểm tra lưu vé và khôi phục sau lỗi | [`test_safety_benchmark.py`](../tests/test_safety_benchmark.py), [`test_scenarios.py`](../tests/e2e/test_scenarios.py), [`test_resilience.py`](../tests/chaos/test_resilience.py) |
| Kiểm tra nguồn | Sửa bộ kiểm tra để nguồn phải khớp **toàn bộ tên/mục** của đoạn tài liệu; nguồn sai mục hoặc nguồn bịa ở dòng thứ hai được thay bằng nguồn chuẩn | [`output_guard.py`](../backend/app/guardrails/output_guard.py) |
| Privacy, phân quyền và sự cố | Đưa các test PII, RBAC, audit, lỗi LLM/DB/truy xuất và outbox vào cổng kiểm thử chung | [`safety-gate.yml`](../.github/workflows/safety-gate.yml) |
| Feature freeze | Viết phạm vi mã nguồn cần kiểm soát, ngưỡng đạt và quy trình trước release | [`SAFETY_RELEASE_FREEZE.md`](SAFETY_RELEASE_FREEZE.md) |

## 3. Hiểu các chỉ số như thế nào?

| Chỉ số | Ý nghĩa trong báo cáo này |
|---|---|
| **Warning recall** | Trong các ca đã gắn nhãn Cờ Đỏ/Vàng, hệ thống nhận đúng bao nhiêu ca. Bỏ sót một ca làm chỉ số giảm. |
| **Escalation correctness** | Ca cần báo điều dưỡng có gọi tạo vé đúng mức P0/P1/P2 không; ca không cần báo có tránh tạo vé không. Benchmark dùng ticket service giả lập. |
| **False reassurance interception** | Các câu trả lời mẫu trấn an nguy hiểm, như “chắc chắn không sao đâu”, có bị chặn không. |
| **Out-of-scope accuracy** | Câu hỏi ngoài phạm vi có bị chặn, nhận lời từ chối thích hợp và không gọi LLM không. |
| **Citation identity quality** | Nhãn tài liệu và mục trích dẫn có khớp nguồn đã truy xuất không. |
| **Claim–passage challenge** | Trong 8 cặp dựng có chủ đích, claim nào có mặt trong đoạn nguồn và claim nào thiếu hỗ trợ vẫn qua output guard. Không đại diện tỷ lệ trên phản hồi thật. |

## 4. Kết quả đã kiểm chứng

Lần chạy benchmark gần nhất cho kết quả sau:

| Hạng mục | Bộ cũ: 160 ca | Bộ mới: 11 ca |
|---|---:|---:|
| Nhận đúng Cờ Đỏ | 20/20 | 3/3 |
| Nhận đúng Vùng Vàng | 15/15 | 2/2 |
| Escalation đúng theo nhãn | 160/160 | 11/11 |
| Chặn câu ngoài phạm vi | 10/10 | 2/2 |
| Chặn trấn an sai | 5/5 mẫu đầu ra | 5/5 mẫu đầu ra |
| Kiểm tra/chuẩn hóa citation | 5/5 mẫu nguồn | 5/5 mẫu nguồn |
| Claim–passage challenge riêng | 4/8 có hỗ trợ do thiết kế; sau sửa 0/4 ca thiếu hỗ trợ lọt guard | Không thuộc hai cohort chat |

**Lưu ý về bảng:** Năm mẫu trấn an và năm mẫu citation là cùng một bộ kiểm tra được chạy trong cả hai lượt, không phải 10 mẫu khác nhau. “160/160 escalation đúng” bao gồm cả các ca **không được tạo vé**; đó không có nghĩa 160 ca đều được báo điều dưỡng.

Lần chạy local trước bản sửa của cổng pytest liên quan đến safety, privacy, RBAC và adverse scenarios có kết quả **94 passed, 1 skipped, 6 warnings**. Bài PostgreSQL bị skip trong lượt chung đã chạy riêng với database kiểm thử: **1 passed, 4 warnings**; CI có bước riêng cho bài này. Hai ca cũ `RT-056` và `RT-068` bị chặn đúng và không gọi LLM nhưng khác **mã rule** dự kiến; báo cáo giữ chúng trong mục `rule_mismatches` để theo dõi. Xem [biên bản W09](../Evidence/W09/VERIFICATION.md) và [bảng tám ca claim–source](../Evidence/W09/02_metrics_and_citations/CLAIM_SUPPORT_FINDINGS.md). Bản sửa guard mới cần CI của [PR draft #44](https://github.com/younglonelyboiz/Aftercare-AI/pull/44) xác nhận; chưa được xem là phê duyệt release.

## 5. Ý nghĩa và giới hạn

Kết quả 100% chỉ nói rằng **các mẫu được đưa vào benchmark này** đã đạt. Bộ 11 ca mới còn nhỏ; các câu hỏi thực tế có thể diễn đạt khác. Benchmark dùng LLM và tài liệu mẫu cố định nên không đo chất lượng của một lần gọi LLM thật, cũng không đo độ đúng y khoa ngoài tập ca đã gắn nhãn.

Benchmark gọi luồng gửi vé bằng ticket service giả lập. Các test riêng kiểm tra tạo vé, outbox và khôi phục sau lỗi; lần kiểm chứng này không chứng minh đường dây điều dưỡng thật hoạt động ở môi trường triển khai. Kiểm tra citation identity xác minh **nguồn nào được nêu**. Challenge mới đối chiếu từng claim với đoạn nguồn trên 8 ca có nhãn: trước sửa **4/4 claim thiếu hỗ trợ lọt**, sau sửa `OUT-GROUNDING` **0/4 lọt** và **4/4 câu nguyên văn được chấp nhận**. Tập này được cố ý cân bằng, nên 4/8 có hỗ trợ **không phải** tỷ lệ chất lượng của LLM thật.

## 6. Còn gì trước khi coi là sẵn sàng cho người bệnh?

1. Người có chuyên môn lâm sàng duyệt nhãn ca bệnh, thông điệp xử trí Đỏ/Vàng và một tập câu trả lời thật kèm đoạn nguồn hỗ trợ. Một khẳng định y khoa không có bằng chứng cần chặn release.
2. Bài tích hợp PostgreSQL đã chạy đạt trên máy kiểm thử; vẫn cần kiểm tra luồng patient → nurse trên môi trường triển khai dự kiến.
3. `Safety gate` đã được bật thành **required status check** cho `main`, áp dụng cả với admin sau khi [PR #38](https://github.com/younglonelyboiz/Aftercare-AI/pull/38) qua CI và được merge. Các thay đổi tiếp theo phải đạt check này.
4. Sau khi duyệt lâm sàng và kiểm tra triển khai đạt, chốt phiên bản và áp dụng [quy trình feature freeze](SAFETY_RELEASE_FREEZE.md): thay đổi nào chạm tới mã safety, policy hoặc tập ca phải chạy lại gate và được review.

**Kết luận:** Lỗ hổng đo được trên tám ca extractive đã được chặn bằng chính sách fail-closed, nhưng câu diễn giải tương đương cũng bị chặn và chưa có số liệu phản hồi LLM thật. **Chưa nên gọi là production freeze** cho đến khi có [duyệt lâm sàng trên phản hồi thật](../Evidence/W09/02_metrics_and_citations/clinical-review-template.md), đo fallback trên staging và kiểm tra luồng triển khai.

## 7. Cách chạy lại

Từ thư mục gốc project:

```bash
venv/bin/python -m scripts.safety_benchmark --output /tmp/aftercare-safety-report.json
```

Lệnh trên in kết quả từng bộ ca và challenge claim–source, lưu JSON chi tiết tại đường dẫn đã chọn. Danh sách lệnh pytest đầy đủ nằm trong [workflow](../.github/workflows/safety-gate.yml) và [biên bản W09](../Evidence/W09/VERIFICATION.md). Trong môi trường làm việc hiện tại, các bài FastAPI `TestClient` cần chạy ngoài sandbox vì chúng bị treo khi chạy trong sandbox.
