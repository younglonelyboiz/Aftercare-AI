# Thử nghiệm định tuyến TEMPLATE / PLAN / ACTION / ANSWER — đánh giá từng bước

**Dữ liệu tổng hợp**: 58 dòng seed (36 câu cá nhân/thao tác từ `docs/DANH_SACH_CAU_CACHE.md` + 22 seed ANSWER
từ `cache_benchmark_v2/seed_pool.jsonl`); 60 câu test do Claude viết tay, nhãn gán theo cách xây dựng,
không trùng nguyên văn câu seed. Không gọi API.

Chạy lại: `cd backend && python ../Data/routing_eval/eval_routing.py` → `ket_qua.json`.

Môi trường: bge-m3 fp16 trên RTX 3050 Ti 4GB, ~7.5 ms/câu (embed theo lô).

## Bước ② — Guard cục bộ (code hiện có: `red_flags`, `PolicyChecker`, `personal_reference`)

| Nhóm | Bị chặn (đúng) |
|---|---|
| Câu kèm triệu chứng (10) | **2/10** |
| Câu xin ngưng / tăng / đổi thuốc (4) | 3/4 (lọt "đổi sang thuốc khác") |
| Câu hợp lệ bị chặn nhầm (36) | 0/36 |

Lọt: "khó thở", "ho nhiều về đêm", "tức ngực", "khò khè", "thở dốc", "ho ra máu", **"nói không thành câu"**.
`red_flags` chỉ bắt dấu hiệu nguy kịch (tím tái, xịt cắt cơn không đỡ), không bắt triệu chứng thường.

→ **Guard hiện tại không đủ làm cổng trước L2.** Cần thêm bộ phát hiện "có nhắc triệu chứng" (từ điển triệu
chứng, không cần LLM): có triệu chứng → classify. Đây là việc phải làm trước, đo riêng recall trên bộ câu triệu chứng.

## Bước ③ — L2 semantic (giả định guard đúng: chỉ xét 36 câu dương + 10 câu cá nhân ngoài danh sách / câu chung chưa seed)

Top-1 đúng (không ngưỡng): **33/36**.

| Ngưỡng | Hit đúng | Miss → classify | Hit sai entry | Câu âm lọt vào cache |
|---|---|---|---|---|
| 0.80 | 33 | 0 | 3 | 1/10 |
| 0.825 | 32 | 1 | 3 | 1/10 |
| 0.85 | 25 | 9 | 2 | 0/10 |
| 0.875 | 21 | 14 | 1 | 0/10 |
| 0.90 | 18 | 18 | 0 | 0/10 |

3 câu top-1 sai:
- "Cho tôi xem kế hoạch điều trị" → `tom_tat_tai_kham` (gold `navigate:plan`) — action và plan cùng chủ đề.
- "Đã dùng thuốc sáng nay rồi" → `doi_chieu_thuoc_hom_nay` (gold `xac_nhan_uong_thuoc`) — câu kể vs câu hỏi.
- "Tóm lại bác sĩ dặn tôi những điều gì" → `huong_dan_dung_thuoc` (gold `tom_tat_tai_kham`) — 2 plan chồng nghĩa.

Câu âm lọt ở 0.80–0.825: "Liều thuốc của tôi tuần trước có thay đổi không" → `bao_cao_tuan_thu_tuan` (0.828).

→ Câu triệu chứng ghép **không tách được bằng ngưỡng**: "Tôi nói không thành câu, khi nào tôi tái khám" đạt 0.885
với `lich_tai_kham_tiep_theo`. Chỉ guard mới chặn được, L2 không thay được.

## Bước ACTION bằng luật từ khóa

Chưa đo. 2/3 lỗi top-1 ở trên dính tới action → nên đo riêng: luật từ khóa cho 5 action, test trên cùng bộ câu.

## Ước tính chi phí (lượt LLM / câu hỏi, không tính tiền vì chưa chốt model)

| Nhánh | Hiện tại | Thiết kế mới |
|---|---|---|
| ANSWER seed (L1/L2 hit) | 1 (classify) với L2, 0 với L1 | 0 |
| TEMPLATE / ACTION | 2 (classify + generate) | 0 nếu hit, 1 nếu qua classify |
| PLAN | 2 | 1 nếu hit, 2 nếu qua classify |
| Còn lại | như cũ | như cũ |

Thêm mỗi câu: 1 lần embed bge-m3 (~8 ms GPU, đã có sẵn cho L2 hiện tại) + guard (code, < 1 ms).

## Thứ tự làm đề xuất (mỗi bước có bài đo riêng)

1. Bộ phát hiện triệu chứng cho guard ② — đo recall trên ≥ 50 câu triệu chứng ghép, mục tiêu 100%.
2. Luật từ khóa ACTION — đo trên bộ câu action + câu triệu chứng ghép.
3. L2 task_type — tinh seed (tách `tom_tat_tai_kham` / `huong_dan_dung_thuoc`), chọn ngưỡng (~0.85 theo số hiện có).
4. Executor từng TEMPLATE / PLAN — test đơn vị với dữ liệu kế hoạch giả.
5. Lắp ráp + chạy lại toàn bộ bộ câu end-to-end.
