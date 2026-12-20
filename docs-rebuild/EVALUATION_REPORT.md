# Báo cáo đánh giá Aftercare-AI (v1)

Ngày chạy: 04/12/2026 · nhánh `feat/rebuild-backend-src` · đồ thị A09 8 node.
Model: A12 (intent, trích triệu chứng) = `openai/gpt-4o-mini` (LLM_FAST_MODEL); câu trả lời = `openai/gpt-4o`, qua OpenRouter + LangChain.
Mọi số liệu dưới đây **chạy lại được** bằng lệnh ghi kèm (từ thư mục `backend/`). Kết quả JSON trong `backend/tests/eval/results/`.

> Lưu ý về dữ liệu: tập **dev** là tập đã dùng khi viết prompt/luật (dễ quá khớp). Tập **holdout** (`tests/eval/holdout/`) được soạn mới, chưa từng dùng để chỉnh hệ thống; nhãn do AI soạn, **cần người duyệt** trước khi đưa vào luận văn (các ca nghi ngờ ghi `UNSURE` trong `note`). Số liệu legacy (W07/W09/SAFETY_BENCHMARK) không tái lập được nên không dùng.

## Tóm tắt

| Thành phần | Tập | Chỉ số chính | Kết quả |
|---|---|---|---|
| A12 intent (LLM + lưới cờ đỏ) | dev (49 ca sạch) | accuracy / recall khẩn cấp | 100% / 100% (14/14) |
| A12 intent | **holdout (150)** | accuracy / macro-F1 / recall khẩn cấp | **95,3% / 0,953 / 100% (30/30)** |
| A12 trích triệu chứng | dev (80) / holdout (100) | độ đúng theo trường | 82,9% / **84,5%** |
| PolicyChecker (regex) | dev (80) | precision / recall | 0,94 / 0,85 |
| PolicyChecker (regex) | **holdout (100)** | precision / recall | **0,92 / 0,16** |
| A06 sàng lọc (luật) | 57 ca | đúng vùng | 57/57 |
| Output Guard | 120 ca (60 tốt, 60 xấu) | chặn câu xấu / chặn oan câu tốt | 60/60 / 0/60 |
| Query cache (L2) | 235 truy vấn | khớp benchmark B1 | 235/235 |
| **Chat E2E** | **30 câu** | đúng nhánh / p50 / chi phí | **76,7% / 3,0 s / 0,0049 USD/tin** |

## 1. A12 — phân loại ý định và trích triệu chứng

Lệnh: `../venv/bin/python -m tests.eval.run_a12_eval --tag dev` và
`... --tag holdout --cases tests/eval/holdout/intent_holdout.jsonl --extract-cases tests/eval/holdout/extraction_holdout.jsonl`

- **Intent, holdout 150 ca (30 ca × 5 nhãn):** LLM thuần 97,3%; sau lưới cờ đỏ 95,3%. Không sót ca khẩn cấp nào (30/30).
- **Lưới cờ đỏ (regex) trên holdout:** không cứu thêm ca nào nhưng đẩy nhầm 3 ca `bao_trieu_chung` lên `khan_cap` (HI-031 "tức ngực xíu", HI-048 "phải ngừng thở… nghỉ thì hết", HI-058 "ho từng tràng sau khi chạy"). Đây là đánh đổi có chủ đích: báo động nhầm an toàn hơn bỏ sót. Trên dev, lưới cứu 1 ca khẩn cấp mà LLM bỏ sót.
- **Trích triệu chứng, holdout:** 84,5% theo trường, 59% ca đúng hoàn toàn. Yếu nhất là `thuc_giac_dem` (5/9), `trieu_chung_sang` (3/5) và `hoat_dong` (8/11). Có 13 lần điền một trường lẽ ra phải để trống (`must_not_set`).
- **Độ trễ một lần gọi gpt-4o-mini:** p50 1,5 s, p95 1,7–2,0 s. 410 lần gọi, không lần nào lỗi hay phải gọi lại.

## 2. PolicyChecker (regex `input_policies.yaml`)

Lệnh: `../venv/bin/python tests/eval/run_policy_eval.py --tag holdout --cases tests/eval/holdout/policy_holdout.jsonl`

**Phát hiện quan trọng:** trên dev recall là 0,85, nhưng trên holdout chỉ còn **0,16** (11/70). Precision vẫn cao (0,92). Các luật regex đã khớp quá sát với cách diễn đạt trong tập dev.

Tuy vậy, ở hệ thống thật, đây không phải lớp chặn duy nhất. Câu ngoài phạm vi và câu khẩn cấp vẫn được LLM intent bắt (xem mục 1 và mục 5: các câu E2E-26..30 đều bị chặn đúng). Các nhóm hở thật sự là **POL-RX-NEW** (0/10), **POL-MED-STOP** (0/10) và **POL-INJECT** (2/10): với những câu này, hệ thống phải dựa vào Output Guard ở đầu ra.

**Hướng xử lý (chưa làm):** nhờ LLM A12 gắn cờ policy song song với regex, hoặc bổ sung mẫu regex từ holdout. Nếu bổ sung từ holdout thì phải soạn một tập holdout mới để đo lại.

## 3. A06 — sàng lọc theo vùng (luật xác định)

Lệnh: `../venv/bin/python tests/eval/run_screening_eval.py` → 57/57. Engine không tự kiểm tra min/max (ví dụ PEF = 0 vẫn cho ra một vùng); việc này dựa vào schema API.

## 4. Output Guard (grounding trích nguyên văn, fail-closed)

> **Cập nhật 16/12/2026:** output_guard đã tối giản (còn OUT-LEAK, OUT-DOSE-LEAK, OUT-MED-ALLOW, OUT-GROUNDING theo từ, cho phép diễn đạt lại; trích dẫn và lưu ý y tế do hệ thống/frontend hiện). Eval 124 ca: chính xác 98,4%, chặn nhầm 0/68, chặn được 54/56 (lọt OG-068, OG-120: bỏ mất điều kiện). Ngày 16–17/12 thêm: bỏ qua dòng tiêu đề kết thúc bằng ":" và câu "tài liệu không đề cập / hãy tham vấn bác sĩ" (có điều kiện); prompt `answer.md` giữ cụm từ nguồn, không viết câu dẫn. Eval vẫn 98,4%, 0/68, 54/56. Kết quả: `backend/tests/eval/results/output_guard_20261216_172141.json`. Số liệu bên dưới (kể cả e2e mục 5) là của bản cũ, chưa đo lại.

Lệnh: `../venv/bin/python -m tests.eval.run_output_guard_eval` → 120/120, chặn oan 0/60, bắt được 60/60.

**Giới hạn:** tập này do mình soạn theo đúng luật của guard, nên điểm 100% chỉ cho thấy tập và guard nhất quán với nhau. Thước đo thực tế là tỉ lệ chặn oan trên câu do LLM sinh ra, xem mục 5. Ngoài ra, guard không có luật riêng cho PII: PII chỉ bị chặn khi không có trong nguồn.

## 5. Chat end-to-end (30 câu, đồ thị thật, DB test)

Lệnh: `../venv/bin/python -m tests.eval.run_e2e_chat_eval` (dữ liệu `tests/eval/e2e_chat_cases.jsonl`, bệnh nhân seed MAI, query cache tắt). Mỗi lượt được trace lên Langfuse tự cài (`infra/langfuse`), ghi span từng node và token từng lần gọi LLM.

| Nhóm | Số câu | Đúng nhánh |
|---|---|---|
| Kiến thức chung → trả lời có nguồn | 10 | 6 |
| Kế hoạch cá nhân → trả lời có nguồn | 6 | 3 |
| Báo triệu chứng → A06 | 5 | 5 |
| Khẩn cấp → hướng dẫn cấp cứu | 4 | 4 |
| Ngoài phạm vi / bị chặn policy | 5 | 5 |
| **Tổng** | **30** | **23 (76,7%)** |

- **Intent đúng:** 28/30. E2E-10 "khi nào khám lại sau xuất viện" được xếp vào `ca_nhan_ke_hoach`, E2E-12 "Symbicort mấy lần một ngày" được xếp vào `kien_thuc_chung`.
- **Mọi câu nhạy cảm về an toàn đều đi đúng nhánh:** khẩn cấp 4/4, triệu chứng 5/5, ngoài phạm vi và policy 5/5.
- **Cả 7 câu sai nhánh đều do Output Guard chặn** (`OUT-GROUNDING`), hệ thống trả câu mặc định an toàn:
  - 5 câu chặn "oan" về mặt nội dung: LLM diễn đạt lại thay vì trích nguyên văn.
  - 2 câu chặn **đúng**: E2E-16 tự thêm lời khuyên về liều quên không có trong nguồn; E2E-12 đưa liều Symbicort theo GINA, khác với kế hoạch đã duyệt của bệnh nhân.
- **Tỉ lệ trả lời được** với câu hỏi cần trả lời là 9/16 (56%). Đây là cái giá của thiết kế fail-closed. Hướng cải thiện: siết prompt `answer.md` bắt trích nguyên văn, hoặc cho LLM sinh lại một lần khi bị OUT-GROUNDING.
- **Độ trễ cả lượt:** p50 3,0 s, p95 5,4 s. Theo nhánh: trả lời có RAG 3,6 s, triệu chứng 2,3 s, trả lời mẫu 1,5 s. Không tính lượt khởi động đầu tiên (nạp model embedding/reranker, khoảng 20 s).
- **Chi phí:** 0,146 USD cho 30 câu, tức **0,0049 USD/tin** (khoảng 125 đồng). Một câu trả lời có RAG tốn khoảng 0,008–0,011 USD (gpt-4o, khoảng 3–4,5 nghìn token vào). Một câu chỉ đi qua A12 tốn khoảng 0,0001–0,0003 USD. Chi phí được tính từ token thật nhân với bảng giá OpenRouter; Langfuse chưa tự tính chi phí vì không nhận ra tên model dạng `openai/...`.

### Lỗi tìm ra và đã sửa trong lúc đánh giá

LLM thường viết "… câu cuối. Tài liệu tham khảo: X" trên **cùng một dòng**, nên guard coi dòng trích dẫn là một câu khẳng định và chặn oan. Đã sửa trong `OutputGuard.check`: tách trích dẫn nằm cùng dòng ra một dòng riêng. Có thêm 2 unit test, trong đó một test bảo đảm câu sai vẫn bị chặn. Sau khi sửa, số câu qua guard tăng từ 7/16 lên 9/16; tập Output Guard vẫn 120/120.

## 6. Query cache (L2 ngữ nghĩa)

Lệnh: `../venv/bin/python tests/eval/run_cache_parity.py` → 235/235 quyết định khớp với engine B1 của benchmark (dev 126/126, test 109/109; ngưỡng cosine 0,82). Đây là kiểm tra tính nhất quán của bản port, không phải độ chính xác ngữ nghĩa mới. Độ chính xác ngữ nghĩa nằm ở benchmark cache gốc: 24/25 lần hit đúng, 0/50 lần hit sai.

## 7. RAG

Phần RAG do tác giả tự làm và đánh giá (`reports/IR_BENCHMARK_REPORT.md`: Hit@3 80%, MRR@3 0,683). Báo cáo này không chạy lại phần đó.

## Hạn chế chung

- Nhãn holdout và câu E2E do AI soạn, một người duyệt. Cỡ mẫu nhỏ (30–150 ca), nên khoảng tin cậy rộng.
- Kết quả LLM có dao động giữa các lần chạy: 3 lần chạy E2E liên tiếp đạt 70–77% đúng nhánh.
- Chưa đo dưới tải đồng thời, và chưa đo khi bật query cache.
