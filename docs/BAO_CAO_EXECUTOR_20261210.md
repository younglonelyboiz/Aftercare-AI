# Báo cáo executor TEMPLATE / ACTION — 10/12/2026

Đã dựng package độc lập cho bốn TEMPLATE, thẻ xác nhận thuốc và bốn ACTION điều hướng. Không nối vào orchestrator/UI. Các kết quả dưới đây đo logic trên fixture tổng hợp, không phải chỉ số lâm sàng hay kiểm thử hệ thống triển khai.

## 1. Phạm vi và cách làm

1. Đối chiếu handoff với `medication_slots`, `render_plan`, tool registry, service kiểm quyền, schema tick và khóa tab frontend.
2. Viết trước **45 ca tổng hợp** và expected bằng tay tại [`Data/executor_eval/cases.jsonl`](../Data/executor_eval/cases.jsonl). Dòng đầu là metadata, không tính vào mẫu số. Expected không được sinh bằng executor.
3. Thêm package [`executors`](../backend/src/modules/assistant/executors/): hàm thuần, renderer cố định, `ExecutorResult`, registry và lớp chạy qua tool.
4. Thêm tool đọc đợt trong package mới, gọi public `care_service.get_episode(ctx, ma_dot)` có kiểm quyền. Không sửa registry planner hiện hành.
5. Đo khớp tuyệt đối toàn bộ dictionary `data`, fallback, đối chiếu lớp chạy với hàm thuần và token số trong văn bản. Tái dùng `wilson()` từ `compute_confidence.py`.
6. Chạy toàn bộ test assistant và kiểm tra hash nguồn cũ.

## 2. Kết quả

Kết quả chi tiết: [`executor_20261210_120202_262409.json`](../backend/tests/eval/results/executor_20261210_120202_262409.json). Thời gian tên file theo Asia/Ho_Chi_Minh.

| Chỉ số | Kết quả, Wilson 95% |
|---|---|
| Data exact (hàm thuần) | 35/35 = 100.00% [90.11; 100.00] |
| Fallback đúng reason, không rò dữ liệu/văn bản | 10/10 = 100.00% [72.25; 100.00] |
| Lớp chạy khớp hàm thuần hoặc fallback yêu cầu | 45/45 = 100.00% [92.13; 100.00] |
| Ca có token số ngoài data | 0/45 (35 ca thành công, 10 fallback văn bản rỗng) |
| Độ trễ trung bình hàm thuần | 0.007502 ms / ca thành công |

| Code | Data exact, Wilson 95% | Fallback, Wilson 95% | Ca có số lạ | Hàm thuần trung bình (ms) |
|---|---|---|---:|---:|
| `doi_chieu_thuoc_hom_nay` | 14/14 = 100.00% [78.47; 100.00] | 2/2 = 100.00% [34.24; 100.00] | 0 | 0.008607 |
| `thuoc_con_thieu_hom_nay` | 3/3 = 100.00% [43.85; 100.00] | 1/1 = 100.00% [20.65; 100.00] | 0 | 0.007100 |
| `xac_nhan_uong_thuoc` | 6/6 = 100.00% [60.97; 100.00] | 3/3 = 100.00% [43.85; 100.00] | 0 | 0.009321 |
| `lich_tai_kham_tiep_theo` | 6/6 = 100.00% [60.97; 100.00] | 1/1 = 100.00% [20.65; 100.00] | 0 | 0.005971 |
| `danh_sach_thuoc_ke_hoach` | 2/2 = 100.00% [34.24; 100.00] | 1/1 = 100.00% [20.65; 100.00] | 0 | 0.013220 |
| `navigate:plan` | 1/1 = 100.00% [20.65; 100.00] | — (n=0) | 0 | 0.000751 |
| `navigate:history` | 1/1 = 100.00% [20.65; 100.00] | — (n=0) | 0 | 0.000611 |
| `navigate:checkin` | 1/1 = 100.00% [20.65; 100.00] | — (n=0) | 0 | 0.000661 |
| `navigate:overview` | 1/1 = 100.00% [20.65; 100.00] | — (n=0) | 0 | 0.000561 |
| `navigate:admin` | — (n=0) | 1/1 = 100.00% [20.65; 100.00] | 0 | — |
| `not_a_code` | — (n=0) | 1/1 = 100.00% [20.65; 100.00] | 0 | — |

**Ca sai:** không có trong 45 ca đo. JSON giữ expected và actual từng ca để kiểm tra. Các code có n=0 không được coi là đạt 100%.

Độ trễ dùng `perf_counter_ns`, một lần gọi mỗi ca thành công sau khi chạy wrapper để kiểm tra parity; bao gồm dispatch hàm thuần, không gồm tool, DB, network hoặc renderer. Đây là số đo local đã warm, không phải benchmark tải/p95.

Bộ kiểm tra số duyệt các giá trị data và so token số với text (không dùng tên trường). Phát hiện số mới nhưng không chứng minh con số được dùng đúng ngữ cảnh. Có test cố tình thêm `999` để xác nhận bộ kiểm tra bắt lỗi.

## 3. Navigate lấy từ frontend

Whitelist nằm tại [`frontend/src/components/Patient/PatientDashboard.jsx:20`](../frontend/src/components/Patient/PatientDashboard.jsx#L20). Dòng 22–25 đọc `?tab=`; dòng 28–36 cập nhật tham số tab.

| Action | data.tab |
|---|---|
| `navigate:plan` | `plan` |
| `navigate:history` | `history` |
| `navigate:checkin` | `checkin` |
| `navigate:overview` | `overview` |

Ngoài whitelist trả `unsupported`. Executor không nhận URL tùy ý và không sửa frontend.

## 4. Các điểm cần diễn giải từ handoff/code thật

- **Tool đọc đợt chưa có:** thêm `GetEpisodeInfoTool` trong `executors/follow_up.py`. Code thật có `get_episode()` kiểm quyền, nên dùng public API này thay vì gọi `get_episode_info()` chưa kiểm quyền rồi tự lặp lại policy.
- **Loại lỗi quyền:** handoff nhắc `ToolPermissionError`, nhưng service thật ném `Forbidden`; cả hai ánh xạ `permission`. Các lỗi khác, tool `ok=False`, thiếu tool hay dữ liệu sai kiểu trả `tool_error`; fallback có data rỗng, text rỗng, evidence rỗng.
- **Thứ tự fallback:** action đọc đợt trước; `episode_ended` ưu tiên khi đồng thời không có plan. Tái khám lấy từ đợt nên không cần plan. Navigate không cần plan/tool.
- **Ngày/giờ:** executor yêu cầu `now` có tz, không tự đọc đồng hồ. Slot thuốc theo lịch luôn dùng `medication_slots`; thêm khử trùng cặp slot. Log nhận date object thật hoặc chuỗi ISO từ JSON. Thuốc khi cần lọc hiệu lực riêng vì hàm slot cố ý bỏ nhóm này.
- **Cửa sổ thẻ:** bao gồm liều chưa ghi nhận có giờ bằng `now+60 phút`, loại liều muộn hơn; không lấy slot ngày mai khi cửa sổ qua nửa đêm. Không đặt `dung_thuc_te_luc` vì chưa có xác nhận bệnh nhân.
- **Payload thẻ:** mỗi item chứa `ten`, `payload` khớp `MedicationTickIn`, và `idempotency_key` ở ngoài payload. Không giả định backend hiện tại nhận thêm khóa này trong body; phần gửi API còn là việc tích hợp sau.
- **Câu thuốc:** các câu mô tả từng thuốc lấy nguyên văn từ `render_plan()` trên thuốc còn hiệu lực; `data` giữ hai nhóm và `cau_nguon`. Không sửa output guard. Chưa xác nhận toàn bộ template tính toán/tiêu đề nhóm đi qua guard hiện hành; kiểm tra số và câu thuốc nguyên văn không thay thế kiểm thử tích hợp guard.
- **Tái khám:** so sánh thời điểm thực, bằng now vẫn sắp tới; số ngày là chênh ngày địa phương. Lịch qua có `so_ngay_con_lai=null`; không bị mô tả là lịch sắp tới.
- **Evidence:** chuyển tiếp evidence do tool cung cấp. Tool log/đợt không có Evidence phù hợp hợp đồng cũ (`tai_lieu`/`ke_hoach`), không tự gán nguồn giả cho số tính toán.
- **Nhãn thuốc thử:** fixture dùng thuốc giả với tên rõ “thử”; không phải hướng dẫn điều trị.

## 5. Giao diện dùng sau này

```python
from src.modules.assistant.executors import execute

# now do bên gọi cung cấp, có tz; ctx là AuthContext thật.
result = execute(code, ctx, ma_dot, now)
# result.ok=False: bên gọi chọn canned_reply theo fallback_reason.
# result.ok=True: data/text/evidence; ACTION chỉ dựng thẻ, không gửi API.
```

Các hàm compute và render trong registry không thực hiện I/O. Tool registry riêng chỉ đọc plan, log và đợt. PLAN chưa triển khai.

## 6. Kiểm chứng

Từ `backend/`:

```bash
../venv/bin/python -m pytest tests/modules/assistant/test_executors.py -q
../venv/bin/python -m pytest tests/modules/assistant -q
../venv/bin/python -m tests.eval.run_executor_eval
```

- Test executor: **64 passed**.
- Toàn bộ assistant: **224 passed**, gồm 160 test cũ và 64 test mới.
- Eval: exit 0, 45 ca đúng; kết quả tạo bằng chế độ `x`, không ghi đè.
- Rà soát độc lập theo handoff: không phát hiện lỗi critical/important; reviewer chạy lại 64 test mới và toàn bộ 224 test assistant, đều pass.
- `git diff --check`: pass.
- Snapshot SHA-256 **172 file** nguồn Python cũ / kết quả eval cũ / JSONL có sẵn: **0 thay đổi**.
- Không gọi LLM/API ngoài, không ghi DB, không thêm dependency/migration, không commit/push.

Đây là kiểm thử đặc tả trên bộ ca do mình dựng, không phải holdout độc lập; CI Wilson có mẫu nhỏ theo code. Chưa đo hành vi người dùng thật, quyền với DB thật, việc bấm thẻ qua UI, hay tích hợp orchestrator/output guard.
