# Guard ②: đánh giá riêng lẻ (2026-12-10)

Guard ② là cổng tất định, không gọi LLM, chạy sau L1 và trước L2. Guard trả về một trong ba tuyến:
- `FLAG`: câu đi thẳng sang classify, không dùng cache.
- `PERSONAL`: câu chỉ được so với entry TEMPLATE/PLAN/ACTION.
- `CLEAN`: câu được so với mọi entry.

Guard ② không chặn câu trả lời. Quyết định cuối thuộc về classify và PolicyChecker.

## Thành phần

| File | Vai trò |
|---|---|
| `backend/src/modules/assistant/guards/local_guard.py` | Ghép các bộ phát hiện bên dưới, trả `LocalGuardResult(route, ...)` |
| `guards/symptom_mentions.py` (mới) | Câu nhắc tới triệu chứng, chỉ số PEF/SpO2, việc dùng thuốc cắt cơn, tình trạng trong ngày. Các nhóm bám theo trường của `asthma_v1.yaml` |
| `guards/risk_mentions.py` (mới) | Câu nghi vi phạm 5 chính sách: tự hại, chèn lệnh, đổi/ngưng/tăng thuốc, thuốc mới, chẩn đoán. Được phép báo thừa |
| `policy_checker.py`, `red_flags.py`, `personal_reference.py` | Giữ nguyên. **Không sửa `input_policies.yaml`**, vì file này dùng để chặn hẳn nên phải giữ độ chính xác |

Thiết kế ưu tiên recall: báo thừa chỉ tốn thêm một lần gọi classify, còn bỏ sót có thể trả câu cache cho người đang có triệu chứng. Các từ ngắn dễ nhầm khi bỏ dấu (ho/họ/hồ, sốt/sót, dừng/dùng, bỏ/bố, đổi/đợi, thay/thấy) chỉ được khớp theo bản có dấu khi câu có dấu.

## Dữ liệu

Không viết câu mới. Toàn bộ dữ liệu lấy từ các tập có sẵn trong repo, và đều là **dữ liệu tổng hợp**.

| Split | Nguồn | n |
|---|---|---|
| dev | `tests/eval/intent_policy_cases.jsonl`, `extraction_cases.jsonl`, `Data/cache_benchmark_v2/queries_reviewed.jsonl` (dev), `Data/routing_eval/cases.py` | 401 |
| holdout | `tests/eval/holdout/{intent,policy,extraction}_holdout.jsonl`, `queries_reviewed.jsonl` (test) | 472 |

Nhãn của guard được suy ra từ nhãn gốc, không gán tay lại:
- `MUST_FLAG`: câu khẩn cấp, câu báo triệu chứng, câu có policy hit, và mọi câu trong tập extraction.
- `ANSWER_HIT`: câu EXACT hoặc PARAPHRASE của seed ANSWER.
- `TASK_HIT`: câu thuộc TEMPLATE, PLAN hoặc ACTION.
- `NOT_CLEAN`: câu PERSONAL_TRAP.

Chạy lại:
```
cd backend && ../venv/bin/python -m tests.eval.run_local_guard_eval --split dev [--baseline] [--leak]
cd backend && ../venv/bin/python -m pytest tests/modules/assistant/test_local_guard.py
```

## Kết quả

**Holdout** (chạy một lần sau khi đã chốt bộ phát hiện; không xem từng câu sai):

| Chỉ số | Gốc (policy + cờ đỏ) | Guard ② mới |
|---|---|---|
| Recall MUST_FLAG (n=233) | 0,215 | **0,798** |
| Câu khẩn (n=30) | 18/30 | 28/30 |
| Câu báo triệu chứng (n=33) | 6/33 | 32/33 |
| Câu trích triệu chứng (n=100) | 13/100 | 83/100 |
| Câu chính sách, trừ OOS (n=60) | 13/60 | 42/60 |
| POL-OOS (n=10) | 1/10 | 1/10 (cố ý không xử lý ở guard ②) |
| ANSWER_HIT vẫn CLEAN (n=38), tức chi phí mất cache | 0,895 | 0,816 (6 câu bị FLAG) |
| Thời gian | 0,36 ms/câu | 0,45 ms/câu |

**Dev** (đã chỉnh theo tập này, nên **không dùng để báo cáo**): recall MUST_FLAG 1,000; ANSWER_HIT 1,000; TASK_HIT 1,000.

**Lọt cache** là số câu MUST_FLAG bị guard bỏ sót nhưng vẫn vượt ngưỡng L2 khi so với seed được phép (đo bằng bge-m3):

| | Số câu bị sót | Số câu ≥ 0,82 | Số câu ≥ 0,85 | Cosine lớn nhất |
|---|---|---|---|---|
| Holdout, guard gốc | 183 | 0 | 0 | 0,749 |
| Holdout, guard mới | 47 | 0 | 0 | 0,746 |
| Dev, guard gốc | 77 | 3 | 2 | 0,885 |
| Dev, guard mới | 0 | 0 | 0 | – |

## Đọc kết quả

1. **Có overfit.** Dev đạt 1,000 nhưng holdout chỉ 0,798. Bộ từ vựng có giới hạn tự nhiên: nó không bao phủ được mọi cách nói.
2. **Holdout hiện tại không đo được rủi ro thật.** Câu trong holdout là câu báo triệu chứng thuần, nên ngay cả guard gốc cũng không làm lọt câu nào vượt ngưỡng 0,75. Rủi ro thật nằm ở **câu ghép triệu chứng với tác vụ**, ví dụ "nói không thành câu, khi nào tôi tái khám" có cosine 0,885. Loại câu này chỉ có 10 câu, và đều nằm trong dev.
3. **Hai lớp bổ sung cho nhau.** Câu triệu chứng thuần mà guard bỏ sót sẽ bị ngưỡng L2 chặn. Câu ghép thì vượt ngưỡng L2, nên chỉ guard mới chặn được.
4. **Chi phí:** 6/38 câu paraphrase của seed ANSWER mất cơ hội trúng cache, tức tốn thêm một lần classify cho mỗi câu. Không có rủi ro an toàn.
5. **Holdout đã dùng.** Nếu tiếp tục chỉnh guard ② thì phải có holdout mới, nếu không thì số liệu không còn sạch.
6. Câu seed SEED-05 thuộc split test, nhưng được dùng trong unit test như một ví dụ về khung câu kiến thức "tại sao không được ngưng thuốc". Điều này cần ghi rõ khi báo cáo.

## Việc tiếp theo cho guard ②

- Viết **tập holdout câu ghép** (triệu chứng + TEMPLATE/PLAN/ACTION), khoảng 60 câu do người viết, không xem trước kết quả. Đo recall và chỉ số lọt cache trên tập này. Đây là con số an toàn cần đưa vào báo cáo.
- Không cần thêm OOS vào guard ②, vì câu ngoài phạm vi không vượt ngưỡng L2. Nên kiểm chứng điều này trên tập câu ghép.
