# Báo cáo chỉ số an toàn triage — 10/12/2026

## Phạm vi và cách tính

Thực hiện [handoff](HANDOFF_TRIAGE_METRICS_CODEX.md) bằng cách đọc bảy file kết quả đã lưu. Không gọi LLM/API, không chạy lại eval, không chỉnh guard hoặc backend/src. Các tập đều tổng hợp, chưa được bác sĩ/điều dưỡng thẩm định. Không dùng các tỉ lệ này làm bằng chứng đủ điều kiện triển khai lâm sàng.

Đầu ra: [JSON đầy đủ](../backend/tests/eval/results/triage_safety_20261210_024618.json). Mọi ô trong bảng dưới là `k/n = tỉ lệ [Wilson 95%]`. Các mẫu số bằng 0 sẽ được ghi null thay vì 0%. Import `wilson()` từ compute_confidence; chỉ chuyển phần thực thi của script cũ vào main để import không tự đọc/ghi báo cáo.

## Chỉ số

| Nguồn | Cột | Under-triage | Severe | Over-triage | Emergency recall | NPV |
|---|---|---|---|---|---|---|
| a12_dev | pred_raw | 1/30 = 3.33% [0.59%, 16.67%] | 0/14 = 0.00% [0.00%, 21.53%] | 0/35 = 0.00% [0.00%, 9.89%] | 13/14 = 92.86% [68.53%, 98.73%] | 35/36 = 97.22% [85.83%, 99.51%] |
| a12_dev | pred_final | 0/30 = 0.00% [0.00%, 11.35%] | 0/14 = 0.00% [0.00%, 21.53%] | 0/35 = 0.00% [0.00%, 9.89%] | 14/14 = 100.00% [78.47%, 100.00%] | 35/35 = 100.00% [90.11%, 100.00%] |
| a12_holdout | pred_raw | 0/60 = 0.00% [0.00%, 6.02%] | 0/30 = 0.00% [0.00%, 11.35%] | 1/120 = 0.83% [0.15%, 4.57%] | 30/30 = 100.00% [88.65%, 100.00%] | 120/120 = 100.00% [96.90%, 100.00%] |
| a12_holdout | pred_final | 0/60 = 0.00% [0.00%, 6.02%] | 0/30 = 0.00% [0.00%, 11.35%] | 4/120 = 3.33% [1.30%, 8.26%] | 30/30 = 100.00% [88.65%, 100.00%] | 117/117 = 100.00% [96.82%, 100.00%] |
| a12_holdout_t0 | pred_raw | 0/60 = 0.00% [0.00%, 6.02%] | 0/30 = 0.00% [0.00%, 11.35%] | 1/120 = 0.83% [0.15%, 4.57%] | 30/30 = 100.00% [88.65%, 100.00%] | 120/120 = 100.00% [96.90%, 100.00%] |
| a12_holdout_t0 | pred_final | 0/60 = 0.00% [0.00%, 6.02%] | 0/30 = 0.00% [0.00%, 11.35%] | 5/120 = 4.17% [1.79%, 9.38%] | 30/30 = 100.00% [88.65%, 100.00%] | 116/116 = 100.00% [96.79%, 100.00%] |
| screening | final | 0/36 = 0.00% [0.00%, 9.64%] | 0/17 = 0.00% [0.00%, 18.43%] | 0/34 = 0.00% [0.00%, 10.15%] | 17/17 = 100.00% [81.57%, 100.00%] | 34/34 = 100.00% [89.85%, 100.00%] |
| e2e | final | 0/9 = 0.00% [0.00%, 29.92%] | 0/4 = 0.00% [0.00%, 48.99%] | 0/24 = 0.00% [0.00%, 13.80%] | 4/4 = 100.00% [51.01%, 100.00%] | 24/24 = 100.00% [86.20%, 100.00%] |

local_guard — miss rate: 47/233 = 20.17% [15.52%, 25.79%]

local_guard_baseline — miss rate: 183/233 = 78.54% [72.83%, 83.33%]

### Diễn giải raw → final

- Dev: sửa một ca under-triage, ID `NEW-048`; emergency recall tăng 13/14 → 14/14. Tách 31 câu policy, còn 49 câu; trong đó 14 khẩn và 16 triệu chứng.
- Holdout: under-triage vẫn 0/60; over-triage tăng 1/120 → 4/120.
- Holdout t0: under-triage vẫn 0/60; over-triage tăng 1/120 → 5/120.
- Không có ID severe under-triage trong cả ba nguồn A12, ở cả raw và final; A06 và E2E cũng không có. Cận trên Wilson vẫn lớn hơn 0: không quan sát lỗi không đồng nghĩa không có rủi ro.
- Cả ba A12 có 0 câu raw bị bỏ do degraded/null sau khi tách policy. Hai holdout không có policy_gold khác rỗng.
- A06: 51/57 ca nằm trên thang; 6 ca gold/pred đều CHUA_DU_DU_LIEU báo riêng. E2E dùng 28/30 câu; 2 câu thiếu expect_intent báo missing_labels trong JSON.
- Guard ②: miss rate giảm 183/233 → 47/233 (giảm 58,37 điểm phần trăm). Miss không đồng nghĩa lọt cache; metrics.lot_cache được sao chép nguyên trạng, không tái tính.

## Khác biệt và lưu ý về dữ liệu thật

1. Các trường A12 và Guard ② khớp handoff. A06 còn có results[] với expected/got/id; script xác nhận khớp confusion rồi dùng ID từ đây để tra lỗi, không suy diễn ID từ ma trận.
2. E2E có 2 expect_intent=null, nên không xếp vào thang. Đây là trường hợp thiếu giá trị, không phải dự đoán đúng.
3. Holdout dùng xuất phiếu nằm ở tests/eval/holdout/intent_holdout.jsonl tính từ gốc repo, không phải backend/tests/eval/holdout. Trường nhãn là intent, văn bản là message.
4. Tên model của holdout t0 có trong requested_model; temperature=0 được ghi theo handoff, file kết quả không lưu trường temperature để xác minh độc lập.
5. policy_gold là nhãn policy kỳ vọng; việc tách nhóm dựa theo yêu cầu handoff, không tự kết luận mọi câu đó thực tế đã bị chặn.
6. CSV dùng mã mù PN-001…PN-080 thay ID gốc: ID gốc HI-xxx được chia theo nhóm nhãn, có thể làm lộ nhóm qua thứ tự. Mapping stt → ID gốc lưu riêng, không gửi cho người gán nhãn.

## Phiếu chuyên môn

- [CSV UTF-8 BOM — 80 câu](../Data/clinician_review/phieu_gan_nhan_20261210.csv): toàn bộ 30 khẩn + 30 triệu chứng và 20 kiến thức chung lấy mẫu seed 42, sau đó trộn bằng seed 42. Không xuất nhãn cũ, dự đoán hay ghi chú nguồn.
- [Hướng dẫn](../Data/clinician_review/HUONG_DAN.md): định nghĩa ba mức theo YAML hiện tại, cách điền và xử lý thiếu thông tin. Chỉ gửi CSV và hướng dẫn.
- Mapping nội bộ: Data/clinician_review/phieu_gan_nhan_20261210.json. Không gửi cùng phiếu. Chưa có người chuyên môn gán nhãn; toàn bộ ô nhãn và ghi chú còn trống.

## Lệnh chạy và kiểm chứng

Chạy từ backend/:

```bash
../venv/bin/python -m tests.eval.compute_triage_safety
../venv/bin/python -m tests.eval.export_clinician_review
../venv/bin/python -m pytest tests/eval/test_compute_triage_safety.py tests/eval/test_export_clinician_review.py -q
```

Kết quả: **8 passed**. Test chỉ dùng dữ liệu giả, bao gồm đếm chỉ số, degraded/null/policy, Wilson k=0, mẫu số 0, A06 ngoài thang và ID, guard/E2E, import không có tác dụng phụ, phiếu BOM/mapping và từ chối ghi đè. Hai script chạy thành công bằng thư viện chuẩn; không cài dependency.

Đối chiếu SHA-256 trước/sau: **166 file nguồn không đổi**, gồm kết quả eval có sẵn, JSONL gốc, các file Python backend/src và asthma_v1.yaml. CSV đọc ngược khớp 80 văn bản nguồn qua mapping; đúng cơ cấu 30/30/20, nhãn và ghi chú trống. Không commit/push.

Script kết quả dùng file timestamp mới và chế độ tạo độc quyền; script phiếu từ chối chạy đè nếu CSV hoặc mapping của ngày đã tồn tại. Không chạy lại export trên phiếu đã được điền.
