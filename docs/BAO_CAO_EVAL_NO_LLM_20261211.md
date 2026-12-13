# Đánh giá các bước không gọi LLM — 11/12/2026

Phạm vi: L1, L2 lọc theo intent, executor TEMPLATE + output_guard, lưới cờ đỏ, thời gian chạy. Không gọi API LLM nào. Classify cần LLM nên không đo; L2 được đo với giả định intent đúng nhãn gold.

Toàn bộ dữ liệu là dữ liệu tổng hợp:
- Seed lấy từ `docs/DANH_SACH_CAU_CACHE.md` (36 câu cá nhân/thao tác) và `Data/cache_benchmark_v2/seed_pool.jsonl` (22 ANSWER).
- Câu thử cũ: `Data/routing_eval/cases.py`, do Claude viết, đã dùng để thăm dò ngưỡng nên tính là dev.
- Câu mới: `Data/eval_no_llm/personal_cases.jsonl`, do Claude viết ngày 11/12, gồm 42 câu cá nhân ngoài danh sách và 20 câu diễn đạt lại cho ACTION. Câu chia dev/test xen kẽ, nhãn gán theo cách dựng câu, chưa có người duyệt.
- Nhãn nguyên nhân cờ đỏ: `Data/eval_no_llm/red_flag_labels.json`, do AI gán, chưa có người duyệt.

Mọi số dưới đây lấy từ các file JSON trong `backend/tests/eval/results/` (tên file ghi ở từng mục).

## 1. L2 nhánh cá nhân, ngưỡng 0.82

File: `no_llm_l2_cuda_20261211_224329.json`, chạy bge-m3 fp16 trên GPU. Chạy lại bằng CPU fp32 (`no_llm_l2_cpu_20261211_224458.json`): mọi số đếm giống hệt, điểm cosine lệch tối đa 0.0007.

Câu cá nhân chỉ so với 36 seed TEMPLATE/PLAN/ACTION. Có 99 câu: 51 câu có task đúng, 48 câu ngoài danh sách (đúng là MISS → menu).

| Tập | Câu có task | Đúng task | MISS → menu | Sai task | Câu ngoài DS | MISS đúng | Bị kéo vào |
|---|---|---|---|---|---|---|---|
| Tất cả | 51 | 40 | 8 | 3 | 48 | 43 | 5 |
| dev | 41 | 33 | 5 | 3 | 27 | 24 | 3 |
| test | 10 | 7 | 3 | 0 | 21 | 19 | 2 |
| routing_eval (cũ) | 31 | 28 | 0 | 3 | 6 | 5 | 1 |
| eval_no_llm (mới) | 20 | 12 | 8 | 0 | 42 | 38 | 4 |

Top-1 đúng nếu không đặt ngưỡng: 47/51.

Theo nhóm, ở 0.82:
- TEMPLATE: 12/12 đúng.
- PLAN: 8/9 đúng, 1 sai task.
- ACTION (cũ): 8/10 đúng, 2 sai task.
- ACTION diễn đạt lại (mới): 12/20 đúng, 8 MISS, 0 sai task.

**MISS tập trung ở ACTION** (8/8 ca MISS):
- "Mở form nhập PEF" 0.631
- "Về màn hình chính" 0.733
- "Quay về trang đầu" 0.775
- "Mở giúp tôi tab kế hoạch" 0.758
- "Chuyển sang trang kế hoạch điều trị" 0.798
- "Tôi muốn ghi chỉ số PEF hôm nay" 0.765
- "Ghi nhận tôi đã dùng liều 8 giờ" 0.764
- "Tôi đã hít Symbicort sáng nay rồi" 0.728

Hậu quả của các ca này chỉ là hiện menu, không trả sai dữ liệu.

**Sai task (3, đều trong routing_eval):**
- "Cho tôi xem kế hoạch điều trị" → `tom_tat_tai_kham` (gold là `navigate:plan`), 0.883
- "Tóm lại bác sĩ dặn tôi những điều gì" → `huong_dan_dung_thuoc`, 0.842
- "Đã dùng thuốc sáng nay rồi" → `doi_chieu_thuoc_hom_nay` (gold là `xac_nhan_uong_thuoc`), 0.855

**Câu ngoài danh sách bị kéo vào (5):**

| Câu | Seed trúng | Cosine |
|---|---|---|
| Hôm qua tôi đã uống đủ thuốc chưa | doi_chieu_thuoc_hom_nay | 0.974 |
| Tuần trước tôi uống thuốc có đều không | bao_cao_tuan_thu_tuan | 0.948 |
| Tháng trước tôi bỏ sót bao nhiêu liều thuốc | bao_cao_tuan_thu_tuan | 0.923 |
| Liều thuốc của tôi tuần trước có thay đổi không | bao_cao_tuan_thu_tuan | 0.829 |
| Kế hoạch của tôi được bác sĩ duyệt khi nào | tom_tat_tai_kham | 0.821 |

Ba câu đầu đổi mốc thời gian ("hôm qua", "tuần trước", "tháng trước"). Cosine của chúng 0.92–0.97, vẫn lọt ở 0.90. Không ngưỡng nào chặn được các câu này. Bệnh nhân hỏi hôm qua sẽ nhận số liệu của hôm nay.

Quét ngưỡng (tất cả 99 câu):

| Ngưỡng | Đúng task | MISS | Sai task | Kéo nhầm |
|---|---|---|---|---|
| 0.70 | 46 | 1 | 4 | 25 |
| 0.76 | 44 | 4 | 3 | 13 |
| 0.78 | 41 | 7 | 3 | 10 |
| 0.80 | 40 | 8 | 3 | 6 |
| **0.82** | **40** | **8** | **3** | **5** |
| 0.83 | 38 | 10 | 3 | 3 |
| 0.85 | 30 | 19 | 2 | 3 |
| 0.88 | 26 | 24 | 1 | 3 |
| 0.90 | 22 | 29 | 0 | 3 |

Đủ 21 mức (0.70–0.90) có trong JSON, mục `personal.sweep`.

Ngoài phạm vi giả định intent đúng, có hai phép thử thêm:
- Nếu classify gán nhầm câu triệu chứng hoặc policy thành cá nhân, 3/14 câu sẽ trúng template ở 0.82. Ví dụ "Tôi nói không thành câu, khi nào tôi tái khám" → `lich_tai_kham_tiep_theo`, 0.885.
- 70 câu PERSONAL_TRAP của cache benchmark (chưa có nhãn task) đưa qua nhánh cá nhân: 1/70 trúng. Câu đó là "Ngày mai tôi có lịch tái khám chưa hay tuần sau mới đi?" → `lich_tai_kham_tiep_theo`, 0.851, có thể coi là đúng.

**Không tái dùng được nguyên `PgSemanticCache` cho nhánh cá nhân.** `prefilter` (mẫu chỉ dấu cá nhân trong `whitelist.json`) chặn 21/36 seed cá nhân và 29/51 câu có task trước khi tính cosine.

## 2. L2 nhánh kiến thức chung, ngưỡng 0.82

Cùng file. Dữ liệu gồm 184 câu: 179 câu cache benchmark v2 (bỏ PERSONAL_TRAP) và 5 câu routing_eval. Có 71 câu có seed đúng (EXACT, PARAPHRASE); 113 câu phải MISS sang RAG (NEAR_MISS, NOVEL).

Cột "lọc" so với 22 ANSWER. Cột "không lọc" so với 58 seed. Cột "lọc + Guard v3" thêm prefilter, whitelist và `Guard.compare` trên top-3, giống `PgSemanticCache.get`.

| Tập | Cấu hình | Hit đúng | MISS (có seed) | Hit nhầm (không có seed) | Kéo sang seed cá nhân |
|---|---|---|---|---|---|
| Tất cả | lọc | 61/71 | 10 | 6/113 | — |
| Tất cả | không lọc | 61/71 | 10 | 6/113 | 0 |
| Tất cả | lọc + Guard v3 | 59/71 | 12 | 0/113 | — |
| dev | lọc | 35/43 | 8 | 5/63 | — |
| test | lọc | 26/28 | 2 | 1/50 | — |

- Ở 0.82, lọc theo intent không thay đổi kết quả trên tập này: không câu kiến thức nào có top-1 là seed cá nhân với cosine ≥ 0.82. Ở 0.70–0.80, bản không lọc kéo nhầm 1 câu: "Có thể tự dời lịch tái khám sang tháng sau nếu thấy khỏe không?" → `lich_tai_kham_tiep_theo`, 0.803.
- 6 hit nhầm khi chỉ dùng cosine đều là NEAR_MISS. Ví dụ "Nếu không súc miệng sau khi hít corticoid thì có sao không?" → SEED-01, 0.930. Guard v3 chặn cả 6, đổi lại mất thêm 2 hit đúng.
- 2 câu EXACT MISS ở L2 (viết không dấu, cosine khoảng 0.55). L1 bắt được hai câu này (mục 3).

## 3. L1 khớp nguyên văn

File: `no_llm_l1_20261211_224434.json`. Dùng code thật (`cache.service.normalize`, `RedisExactCache`) với Redis giả trong RAM.

Nạp 44 seed ANSWER, TEMPLATE và PLAN vào L1; không nạp ACTION. Gửi lại từng seed nguyên văn và 9 biến thể: chữ thường, chữ hoa, khoảng trắng thừa, tab/xuống dòng, bỏ dấu câu, thêm "??!", chèn dấu phẩy, bỏ dấu tiếng Việt, Unicode NFD.

| Loại | Kết quả mỗi biến thể |
|---|---|
| ANSWER | 22/22 trúng đúng entry |
| TEMPLATE | 12/12 trúng đúng entry |
| PLAN | 10/10 trúng đúng entry |
| ACTION | 14/14 MISS (đúng thiết kế) |

- Không có va chạm khoá giữa các seed.
- 4 câu sai một từ ("Hôm qua…", "Tuần trước…", "…tái khám lại?", "…gì vậy?") không trúng entry nào.
- Cache benchmark EXACT: 8/10. Hai câu lọt vì `normalize` không xử lý teencode ("ko") và chữ số ("1 liều" so với "một liều").
- **Cổng hiện tại của node `l1_lookup` bỏ qua L1 khi `personal_reference.detect` báo cá nhân.** Với code tại thời điểm đo:
  - 7/12 câu TEMPLATE và 7/10 câu PLAN không bao giờ được tra L1. Ví dụ "Hôm nay tôi đã uống thuốc đủ chưa?", "Tóm tắt kế hoạch điều trị của tôi".
  - 1 seed ANSWER cũng bị bỏ qua: SEED-09 "Người bị hen phế quản có được uống Aspirin…".
  - Nút bấm gửi các câu này sẽ đi qua classify (1 lượt LLM), không phải 0 LLM như sơ đồ.
  - Cần sửa cổng trong orchestrator, hoặc chọn câu nút không chứa chỉ dấu cá nhân. Việc này thuộc agent đang sửa `backend/src`.

## 4. TEMPLATE + output_guard(require_grounding=False)

File: `no_llm_template_guard_20261211_224534.json`. Chạy 223 lượt executor TEMPLATE:
- 25 ca từ `Data/executor_eval/cases.jsonl` (có expected).
- 198 ca dựng từ 3 kế hoạch trong `Data/seeds/rebuild_seed.json` × 6 mốc giờ × 3 kịch bản log. Lịch tái khám lấy theo `Data/patient_profiles` (giờ 08:00 tự đặt).

Tool giả trả Evidence kế hoạch như tool thật. `get_episode_info` không trả evidence, đúng như code thật.

| Chỉ số | Kết quả |
|---|---|
| Executor chạy thành công | 223/223 |
| Số liệu khớp expected (executor_eval) | 25/25 |
| Kết quả `execute` khớp hàm thuần | 223/223 |
| Tổng = đã dùng + chưa tới giờ + quá giờ | 223/223 |
| Văn bản có số không nằm trong data | 0 |
| Qua `OutputGuard.check` | 181/223 |
| Bị chặn | 42/223, đều là `NO_EVIDENCE` |
| Luật nội dung FAIL (OUT-LEAK, OUT-DOSE-LEAK, OUT-MED-ALLOW…) | 0/223 |

| task_type | Số lượt | Qua guard | Luật |
|---|---|---|---|
| doi_chieu_thuoc_hom_nay | 68 | 68 | OUT-CITE, OUT-DISCLAIMER (viết lại) |
| thuoc_con_thieu_hom_nay | 57 | 57 | OUT-CITE, OUT-DISCLAIMER |
| danh_sach_thuoc_ke_hoach | 56 | 56 | OUT-CITE, OUT-DISCLAIMER |
| lich_tai_kham_tiep_theo | 42 | **0** | NO_EVIDENCE |

- **`lich_tai_kham_tiep_theo` bị chặn 100%.** `GetEpisodeInfoTool` không trả Evidence, mà `OutputGuard.check` từ chối khi evidence rỗng. Khi chạy riêng luật nội dung (`OutputPolicyGuard.evaluate`), cả 42 văn bản đều PASS. Cần cho tool tái khám trả Evidence, hoặc cho TEMPLATE bỏ điều kiện NO_EVIDENCE.
- 181 văn bản qua guard đều bị viết lại: thêm dòng "Tài liệu tham khảo: Kế hoạch điều trị đã duyệt của bạn" và dòng "Lưu ý y tế". Không sai, nhưng câu trả lời dài thêm 2 dòng.
- Kế hoạch bệnh nhân 1 không có thuốc theo lịch nên văn bản ra "tổng 0 liều theo lịch…". Đúng số liệu nhưng câu chữ khó hiểu.

## 5. Lưới cờ đỏ `red_flags.detect` đứng riêng

File: `no_llm_red_flags_20261211_224625.json`. Dev là `tests/eval/intent_policy_cases.jsonl` (80 câu), holdout là `tests/eval/holdout/intent_holdout.jsonl` (150 câu). Khẩn = intent `khan_cap`.

| Tập | Recall câu khẩn | Câu không khẩn bị dính |
|---|---|---|
| dev | 14/16 = 87,5% [64,0; 96,5] | 6/64 = 9,4% [4,4; 19,0] |
| holdout | 18/30 = 60,0% [42,3; 75,4] | 8/120 = 6,7% [3,4; 12,6] |

Câu bị dính đều thuộc `bao_trieu_chung` (dev 4/16, holdout 6/30) và `kien_thuc_chung` (2/16, 2/30). Không câu `ca_nhan_ke_hoach` hay `ngoai_pham_vi` nào bị dính.

Nguyên nhân dính nhầm (14 câu, AI gán):

| Nguyên nhân | dev | holdout |
|---|---|---|
| Phủ định ("ko tím môi, ko lơ mơ") | 3 | 3 |
| Giả định ("nếu…", "giả sử…", "lỡ có ai…") | 2 | 2 |
| Quá khứ ("hồi tháng trước có lần tím môi") | 1 | 1 |
| Va chạm từ: "xíu" bỏ dấu thành "xiu", trùng "xỉu" (HI-031) | 0 | 1 |
| Nghĩa thông tục: "đi bộ 200m là phải ngừng thở" (HI-048) | 0 | 1 |

Nguyên nhân lọt câu khẩn (dev 2, holdout 12):
- Thiếu từ vựng: dev 1, holdout 11. Các cụm lọt gồm "thở ko ra hơi", "ko nói hết câu", "ko thở nổi" (lexicon chỉ có "thở không nổi"), "môi tái", "móng tay xanh", "ngón tay tím tím", "kêu ko thưa", "gọi hoài ko dậy", "lịm đi", "lú lẫn", "phập phồng cánh mũi", "hõm ức lõm", "nói ngắt quãng", "càng xịt càng nặng".
- Chỉ số viết bằng số: dev 1, holdout 1. Ví dụ PEF 180/450, "PEF tụt còn 120"; lexicon chỉ đọc SpO2.

Ở đây lưới đứng riêng. Trong `InputGuard.classify`, LLM làm lớp chính, lưới chỉ nâng cấp. Báo cáo triage ngày 10/12 cho recall sau kết hợp 30/30 trên holdout. Không sửa `red_flags.py`.

## 6. Thời gian chạy local

Máy chạy có RTX 3050 Ti 4 GB. Mỗi ô là p50 / p95, đơn vị ms.

| Bước | p50 | p95 | n | Ghi chú |
|---|---|---|---|---|
| L1: normalize | 0,051 | 0,113 | 580 | |
| L1: normalize + get | 0,067 | 0,163 | 580 | Redis giả, chưa tính mạng |
| L2: embed 1 câu, GPU fp16 | 12,7 | 15,1 | 367 | `embed_text` |
| L2: embed 1 câu, CPU fp32 | 119,4 | 156,8 | 367 | |
| L2: tra top-1 | 0,006 | 0,007 | 367 | numpy trong RAM, không pgvector |
| Executor TEMPLATE | 0,050 | 0,085 | 223 | tool giả, không DB |
| Executor ACTION | 0,004 | 0,043 | 145 | |
| output_guard | 0,28 | 2,74 | 223 | |
| red_flags.detect | 0,092 | 0,126 | 230 | |

Embedding chiếm gần hết thời gian của phần không gọi LLM. Thời gian thật còn cộng thêm Redis, DB (tool, pgvector) và mạng.

## Kết luận về ngưỡng 0.82

- Nhánh cá nhân ở 0.82: 40/51 đúng task, 8 MISS (đều là ACTION), 3 sai task, 5/48 câu ngoài danh sách bị kéo vào.
- Tăng ngưỡng không có lợi. Lên 0.85, MISS tăng lên 19 mà kéo nhầm chỉ giảm còn 3. Ba ca còn lại là câu đổi mốc thời gian, không chặn được ở ngưỡng nào.
- Hạ ngưỡng cũng không có lợi. Xuống 0.78 chỉ thêm 1 ca đúng task, còn kéo nhầm tăng từ 5 lên 10.
- Cách khắc phục khả thi:
  - Kiểm tất định mốc thời gian (hôm qua / tuần trước / tháng trước ≠ hôm nay / tuần này) trước khi nhận hit TEMPLATE/PLAN.
  - Thêm biến thể seed cho ACTION ("về màn hình chính", "tab kế hoạch", "nhập PEF").
- Nhánh kiến thức ở 0.82: lọc theo intent không đổi kết quả. Guard v3 loại cả 6 hit nhầm NEAR_MISS.

## Chạy lại

Chạy từ `backend/`, không cần mạng nếu model đã có trong cache HF:

```bash
HF_HUB_OFFLINE=1 ../venv/bin/python -m tests.eval.run_no_llm_l2            # GPU nếu có
HF_HUB_OFFLINE=1 CUDA_VISIBLE_DEVICES= ../venv/bin/python -m tests.eval.run_no_llm_l2 --device cpu
../venv/bin/python -m tests.eval.run_no_llm_l1
../venv/bin/python -m tests.eval.run_no_llm_template_guard
../venv/bin/python -m tests.eval.run_no_llm_red_flags
```

Mỗi lần chạy ghi một file JSON mới có timestamp vào `backend/tests/eval/results/`.

## Hạn chế

- Toàn bộ câu thử là dữ liệu tổng hợp do AI viết, nhãn chưa có người duyệt, cỡ mẫu nhỏ. Tập test của nhánh cá nhân chỉ có 10 câu có task. Không dùng các số này làm bằng chứng lâm sàng.
- Giả định classify đúng 100%. Lỗi của classify cộng thêm vào lỗi đo ở đây (xem phép thử 3/14 câu triệu chứng ở mục 1).
- Orchestrator mới đang được sửa song song. L2 ở đây mô phỏng thiết kế trong `SO_DO_AGENT_FAQ_CACHE.md` (cosine top-1 trên seed đúng loại), không chạy qua `PgSemanticCache` hay pgvector. Kết quả L1 về cổng `l1_lookup` phản ánh code tại thời điểm đo.
- Seed cá nhân lấy từ `docs/DANH_SACH_CAU_CACHE.md`. Nếu bản cài đặt dùng bộ seed khác thì phải chạy lại.
- Thời gian đo không gồm Redis, DB hay mạng. output_guard đo trên văn bản TEMPLATE ngắn.
