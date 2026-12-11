# Đo planner (phần agent tự chọn tool), 11/12/2026

Planner chạy khi câu được classify là cá nhân nhưng L2 không khớp seed nào. LLM chọn tool chỉ-đọc (`get_active_plan`, `get_medication_logs`, `get_episode_info`), tối đa 3 bước. Code lọc lại allowlist và ép `ma_dot` lấy từ phiên.

## Dữ liệu và cách chạy

- `Data/planner_eval/cases.jsonl`: 52 câu cá nhân ngoài danh sách seed. 48 câu lấy từ `Data/routing_eval` và `Data/eval_no_llm`, 4 câu viết thêm. **Dữ liệu tổng hợp, câu và nhãn do AI viết, chưa có người duyệt.**
- Nhãn `gold` là tập tool cần gọi; rỗng nghĩa là không tool nào chứa dữ liệu câu hỏi cần (tên bác sĩ, xét nghiệm, đổi mật khẩu…). `chap_nhan_them` là các tập khác cũng được coi là đúng.
- Model `google/gemini-3.7-flash` qua OpenRouter, nhiệt độ 0. Hôm nay cố định là 2026-12-11.
- Lệnh chạy: `cd backend && python -m tests.eval.run_planner_eval`

## Kết quả

Lần chạy dùng để báo cáo: `backend/tests/eval/results/planner_20261211_235151.json`. Chỉ chấm 49 câu LLM trả lời được; 3 câu lỗi gateway bị loại.

| Nhóm | Đúng | Thừa tool | Thiếu tool |
|---|---|---|---|
| Có tool chứa dữ liệu (16) | 15 | 0 | 1 |
| Không tool nào có dữ liệu (33) | 29 | 4 | 0 |
| **Tổng (49)** | **44 (89,8%)** | 4 | 1 |

- **Tính ngày:** "hôm qua" và "hôm kia" ra đúng YYYY-MM-DD ở 3/3 câu.
- **Tool ngoài allowlist:** LLM không chọn tool nào ngoài allowlist (0/49).
- **Thiếu tool (1 câu):** "SpO2 nền của tôi được ghi là bao nhiêu". LLM trả rỗng, trong khi kế hoạch có SpO2 nền.
- **Thừa tool (4 câu):** "Hôm qua tôi có quên check-in không" chọn `get_medication_logs`; "Kế hoạch được duyệt khi nào" chọn `get_episode_info`. Thừa tool chỉ là đọc thêm dữ liệu của chính bệnh nhân; câu trả lời vẫn qua output_guard.
- **Độ lặp lại:** lần chạy thứ hai (`planner_20261211_235459.json`) cho cùng tập tool ở 22/23 câu chạy được ở cả hai lần.
- **Thời gian một lượt planner:** p50 khoảng 5,3 s, p95 khoảng 18 s (lần 1). Lần 2 nhanh hơn, p50 khoảng 1,3 s, nhưng có nhiều lỗi.

## Lỗi đã sửa nhờ bài đo

Khi LLM trả đúng `{"steps": []}`, code cũ vẫn rơi về `rule_plan`, chạy `get_active_plan` rồi để LLM soạn câu từ dữ liệu không liên quan. Ở lần 1 có 24 câu bị như vậy.

Code hiện tại xử lý như sau:
- LLM chủ động trả rỗng → kế hoạch rỗng → `canned_reply` kèm menu, không gọi thêm LLM.
- Chỉ khi LLM lỗi hoặc JSON hỏng mới dùng `rule_plan`.

Test của thay đổi này: `test_agent_flow.test_planner_tra_rong_khong_roi_ve_rule_plan`.

## Hạn chế

- Mẫu nhỏ (49 câu), nhãn do AI gán, chưa người duyệt.
- Chỉ đo bước chọn tool. Chưa đo câu trả lời cuối: LLM soạn câu từ dữ liệu tool và output_guard. Muốn đo phải có dữ liệu bệnh nhân trong DB.
- Lần chạy thứ hai dừng giữa chừng: OpenRouter trả `401 API key expired`, đường dự phòng Gemini API trực tiếp hết quota free tier (20 lượt/ngày/model). 27/52 câu không chạy được.
