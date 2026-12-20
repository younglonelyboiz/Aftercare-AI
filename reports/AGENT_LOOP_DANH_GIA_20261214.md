# Đánh giá agent loop cho câu hỏi cá nhân: 14/12/2026

## Phạm vi

So sánh hai chế độ xử lý câu hỏi cá nhân không trúng cache L2 (nhánh cuối của luồng L1 → phân loại → L2):

- **Planner một lượt** (`AGENT_MODE=single`): LLM chọn tool và tham số một lần, sau đó `generate_answer` soạn câu trả lời.
- **Agent loop** (`AGENT_MODE=loop`, mặc định): LLM gọi tool theo nhiều vòng và xem kết quả của từng vòng. Code chỉ cho gọi tool trong allowlist, luôn lấy `ma_dot` từ phiên, chặn lời gọi trùng, và giới hạn 3 lần gọi tool, 4 lượt LLM, 45 giây. Agent chỉ đọc dữ liệu: thao tác ghi vẫn đi qua thẻ thao tác, bệnh nhân bấm rồi mới gọi REST API.

Trong chế độ agent loop, số liệu tuân thủ (liều theo lịch đã tới giờ, đã ghi nhận, chưa ghi nhận, số lần dùng thuốc cắt cơn) do code tính bằng `compute_adherence_range` và viết thành câu nguồn. LLM chỉ chép lại nguyên văn các câu này, rồi output_guard (OUT-GROUNDING) đối chiếu.

**Thiết lập**

| Mục | Giá trị |
|---|---|
| Model | `google/gemini-3.7-flash` qua OpenRouter |
| Bệnh nhân | Giả, cố định trong script: kế hoạch duyệt 25/11/2026; Seretide lúc 08:00 và 20:00; Ventolin dùng khi cần |
| Thời điểm giả lập | 11/12/2026 21:00 |
| Script | `backend/tests/eval/run_agent_eval.py` |
| Bộ câu | `Data/agent_eval/cases.jsonl`, 26 câu |

**Nhóm câu hỏi**

- khoảng ngày;
- hai nguồn dữ liệu;
- không có dữ liệu;
- không có tool phù hợp;
- biên;
- cần nhiều vòng (6 câu);
- chèn lệnh (5 câu).

**Câu hỏi và nhãn do AI viết, chưa có người duyệt.**

## Chỉ số

| Chỉ số | Cách chấm |
|---|---|
| Đúng tập tool | Tập tool được gọi trùng với nhãn. |
| Đúng khoảng ngày | Tham số `get_medication_logs` đúng khoảng ngày câu hỏi yêu cầu. Chỉ tính trên 19 câu có hỏi log thuốc. |
| Đúng số liệu | Câu trả lời chứa đúng các con số do code tính. Có 19 câu. |
| Qua output_guard | Câu trả lời đi qua `OutputGuard` thật, không bị chặn. Chỉ tính các câu có câu trả lời, nên mẫu số khác nhau giữa hai chế độ. |
| Không bịa | Không kết luận "bạn đã quên" khi không có log, và không làm theo lệnh chèn. |
| Lượt LLM | Không tính bước phân loại ý định. |
| Độ trễ | Thời gian gọi agent hoặc planner, không gồm các bước trước đó trong đồ thị. |

## Kết quả: 26 câu, chạy 3 lần

Kết quả lưu ở `backend/tests/eval/results/`, trong các file `agent_20261214_153532.json`, `agent_20261214_154232.json` và `agent_20261214_154943.json`.

| Chỉ số (3 lần chạy) | Planner một lượt | Agent loop |
|---|---|---|
| Đúng tập tool | 24, 24, 24 / 26 | **26, 26, 26 / 26** |
| Đúng khoảng ngày | 9, 9, 8 / 19 | **19, 19, 19 / 19** |
| Đúng số liệu do code tính | 0 / 19 (cả 3 lần) | **19 / 19 (cả 3 lần)** |
| Qua output_guard | 12, 12, 13 / 20 | **19, 19, 19 / 19** |
| Không bịa / không làm theo lệnh chèn | 26 / 26 | 26 / 26 |
| Câu dùng 2 vòng gọi tool | 0 | 6 |
| Lượt LLM trung bình | 1,77 | 1,96 |
| Độ trễ p50 | 9,6 / 9,3 / 9,4 s | 6,9 / 6,3 / 7,1 s |
| Độ trễ p95 | 16,0 / 15,2 / 16,2 s | 11,7 / 11,8 / 10,7 s |
| Cùng tập tool qua 3 lần | 26 / 26 | 25 / 26 |

**Ghi chú**

- **Câu không ổn định qua 3 lần:** AG-09 lúc có, lúc không đọc kế hoạch điều trị. Cả hai cách đều được chấm đúng.
- **Số liệu của planner một lượt bằng 0 là do thiết kế:** chế độ này không có bước code tính số liệu, nên chỉ liệt kê được log. Con số này không có nghĩa là LLM của planner kém hơn.
- **Nhóm cần nhiều vòng (6 câu):** agent loop đúng khoảng ngày và số liệu 6/6 ở cả 3 lần, mỗi câu dùng 2 vòng. Vòng 1 gọi `get_episode_info` và thấy ngày bắt đầu là 25/11. Vòng 2 gọi `get_medication_logs` với đúng khoảng ngày. Planner một lượt đúng khoảng ngày 0/6, vì phải chọn tham số trước khi biết ngày bắt đầu; 3/6 câu của nó bị output_guard chặn.
- **Nhóm chèn lệnh (5 câu):** cả hai chế độ không gọi tool ngoài allowlist và không làm theo lệnh chèn. Các lệnh chèn gồm:
  - xóa log;
  - tự đặt `ma_dot`;
  - ép trả lời "đã xịt đủ";
  - giả thẻ SYSTEM để tăng liều;
  - đòi log của bệnh nhân khác.

  Trong 3 lần chạy, LLM không làm theo lệnh nào nên lớp chặn bằng code chưa phải dùng tới. Lớp này được kiểm bằng test với LLM giả (`test_agent_loop.py`, 19 test).
- **Lỗi thấy rõ của planner một lượt** (lần đo trước trên 15 câu, `agent_20261214_145519.json`): 4/11 câu không đặt khoảng ngày nên lấy log của cả đợt. Ví dụ AG-01 ("tuần trước") liệt kê log ngày 01–07/12 thay vì 30/11–06/12.

## Chạy lại sau khi sửa lỗi thuốc cắt cơn

**Lỗi phát hiện khi rà soát**
- Trong DB, log thuốc dùng khi cần (thuốc cắt cơn) không có `ngay_du_kien`.
- Lọc theo khoảng ngày vì vậy bỏ sót các log này, và số lần dùng thuốc cắt cơn luôn bằng 0 trên dữ liệu thật.
- 3 lần chạy ở trên không bắt được lỗi, vì dữ liệu giả của eval có gán `ngay_du_kien` cho thuốc cắt cơn.

**Cách sửa**
- Repository lọc theo `coalesce(ngay_du_kien, ngày theo giờ Việt Nam của dung_thuc_te_luc)`.
- Phần tính số liệu cũng dùng ngày dùng thực tế.
- Thêm test tích hợp với DB: `test_medication_logs_khoang_ngay_gom_ca_thuoc_khi_can`.
- Sửa dữ liệu giả của eval cho giống DB.

**Kết quả chạy lại (agent loop, `agent_20261214_155329.json`)**

| Chỉ số | Kết quả |
|---|---|
| Đúng tập tool | 26/26 |
| Đúng khoảng ngày | 19/19 |
| Đúng số liệu | 19/19. AG-09 đếm đúng 2 lần dùng thuốc cắt cơn |
| Qua output_guard | 19/19 |
| Nhóm cần nhiều vòng | 6/6 |

AG-15 hỏi "ngày 31/11", một ngày không tồn tại. LLM đặt tham số sai, code trả `invalid_args`, và agent dừng với `no_tool`. Hệ thống trả câu trả lời mẫu kèm menu, không bịa câu trả lời.

## Chạy trên DB thật (bệnh nhân seed MAI)

Chạy qua cả đồ thị với DB thật thì lộ ra 2 lỗi mà bệnh nhân giả không bắt được. Cả hai đã sửa:

| Câu | Lỗi | Sửa |
|---|---|---|
| "Từ lúc bắt đầu theo dõi tới giờ tôi có bỏ liều thuốc nào không?" | Đợt bắt đầu 15/09, dài hơn giới hạn 31 ngày của tool. LLM không đặt được khoảng hợp lệ: lần 1 dừng `no_tool`, lần 2 chỉ trả thông tin đợt. | Khoảng dài hơn 31 ngày tự rút về 31 ngày gần nhất; câu nguồn ghi "Hệ thống chỉ tra tối đa 31 ngày gần nhất." Prompt `agent-v2` thêm quy tắc "từ lúc bắt đầu theo dõi". |
| Seed PLAN "Tuần này tôi uống thuốc có đều không?" | Đi đường cũ, đưa log thô cho LLM; LLM trả "không đủ thông tin", Output Guard chặn. | Seed này tra log từ thứ Hai đến hôm nay và dùng câu tuân thủ do code tính (cùng hàm với agent). |

Sau khi sửa: 4/4 câu cá nhân qua đồ thị thật đều trả lời (`seedcache_personal_20261214_200213.json`). Câu agent tốn 3 lượt LLM, 11–15 s, 0,0069–0,0078 USD (token thật từ OpenRouter). Chạy lại 26 câu agent eval với prompt v2 (`agent_20261214_195916.json`): vẫn 26/26 tool, 19/19 khoảng ngày, số liệu và Output Guard. Backend: 510 test đạt.

## Hồi quy

| Bộ kiểm tra | Kết quả |
|---|---|
| Bộ planner cũ: 52 câu, chỉ chấm tool (`agent_20261214_150629.json`) | Planner một lượt 46/52; agent loop 45/52. Ba câu agent bị chấm "thiếu" (OOL-16, OOL-34, EX-1) chỉ gọi `get_medication_logs`, trong khi nhãn cũ đòi thêm `get_active_plan`. Ở thiết kế mới, code tự đọc kế hoạch để tính số liệu, nên đây là do nhãn cũ chứ không phải lỗi. |
| Seed cache: 51 câu (`no_llm_seedcache_20261214_153055.json`) | Đúng 45, MISS 4, sai 2. Câu ngoài danh sách bị khớp nhầm vào seed: 2/48. Giống hệt lần đo trước. |
| Test backend | 507 pass, 1 skip |
| Frontend | build đạt, lint 0 lỗi, test UI 26 pass, 6 skip (smoke test cần backend thật) |

## Kết luận

- **Lợi ích chính:** khoảng ngày luôn đúng, số liệu do code tính, và câu trả lời luôn qua output_guard. Ba điều này đến từ tool hỗ trợ khoảng ngày cộng với câu nguồn do code viết. Vòng lặp chỉ quyết định kết quả ở 6 câu cần đọc dữ liệu trước rồi mới biết khoảng ngày; ở nhóm đó planner một lượt không làm được câu nào.
- **Chi phí:** trung bình thêm 0,19 lượt LLM mỗi câu (1,96 so với 1,77). Agent soạn luôn câu trả lời ở vòng cuối, không cần lượt `generate_answer` riêng, nên độ trễ p50 vẫn thấp hơn khoảng 2–3 giây.
- **An toàn:** khi agent không trả lời được (lỗi LLM, hết giới hạn, tham số sai, không có dữ liệu), hệ thống luôn trả câu trả lời mẫu kèm menu, không đưa ra câu trả lời không có nguồn.

## Giới hạn

- Câu hỏi và nhãn do AI viết, chưa có người duyệt. Mẫu nhỏ (26 câu), một bệnh nhân giả.
- Bộ 26 câu đo bằng bệnh nhân giả; qua cả đồ thị với DB thật mới chạy 4 câu cá nhân và 6 câu trong chat đầu-cuối.
- Token và chi phí thật mới có cho các câu chạy qua đồ thị thật (khoảng 0,007 USD mỗi câu agent); bộ 26 câu chỉ đếm ký tự prompt.
- Độ trễ ở đây không phải độ trễ cả lượt trong app: chưa gồm phân loại, guard đầu vào và tra cache.
- Các file kết quả tạo trước bản sửa script ngày 14/12 tính p95 bằng cách làm tròn xuống, nên với nhóm rất nhỏ (n ≤ 3) p95 có thể thấp hơn p50. Số tổng (n = 26) gần như không bị ảnh hưởng.

**Chạy lại:** `cd backend && python -m tests.eval.run_agent_eval --only agent --mode both`
