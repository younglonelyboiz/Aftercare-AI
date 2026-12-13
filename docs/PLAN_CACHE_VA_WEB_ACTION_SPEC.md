# Spec: Route Cache + Plan Cache cho tác vụ cá nhân, và Web Action cho bệnh nhân

Người thực hiện: Astra · Người nghiệm thu: Claude · Phạm vi: chỉ phía **bệnh nhân** (không làm nghiệp vụ bác sĩ).

## 0. Hiện trạng (đọc trước khi sửa)

Đồ thị LangGraph 9 node — `backend/src/modules/assistant/orchestrator/builder.py`:

```mermaid
flowchart TD
  S([START]) --> L1[l1_lookup<br/>khớp chính xác, không LLM]
  L1 -- HIT --> F[finalize<br/>ghi cache + lưu]
  L1 -- MISS --> C[classify_input<br/>Gemini + guard]
  C -- khẩn/chặn/ngoài phạm vi/lỗi --> CR[canned_reply]
  C -- bao_trieu_chung --> SI[symptom_intake]
  C -- kien_thuc_chung, không chỉ dấu cá nhân --> QC[query_cache_lookup L2]
  C -- ca_nhan_ke_hoach --> R[retrieve<br/>select_tools theo luật + chạy tool]
  QC -- HIT --> F
  QC -- MISS --> R
  R --> G[generate_answer] --> OG[output_guard] --> F
  R & G & OG -- lỗi --> CR
  CR --> F
  SI --> F
  F --> E([END])
```

Vấn đề đã xác minh:
- `planning/tool_selection.py:25` luôn thêm `search_knowledge` → câu cá nhân vẫn chạy RAG.
- `planning/plan_cache.py` chỉ là khung, `enabled=False`; `nodes.py:287` luôn ghi `plan_cache=BO_QUA`.
- Bảng `agent_plan_templates` có CHECK `intent IN ('kien_thuc_chung','ca_nhan_ke_hoach')` (`planning/models.py:30`).
- Tool hiện có: `get_active_plan`, `get_medication_logs` (chưa có evidence), `search_knowledge`.

## 1. Nguyên tắc thiết kế

1. **Cache câu trả lời chỉ cho kiến thức chung** (L1, L2). Câu trả lời cá nhân không bao giờ được cache.
2. **Tác vụ cá nhân cache "cách làm", không cache kết quả**: hai tầng
   - *Route Cache*: câu hỏi → `task_type` (thay lượt LLM phân loại).
   - *Plan Cache*: `task_type` → plan template (thay lượt LLM lập plan).
   Tool luôn chạy lại để lấy dữ liệu mới của đúng bệnh nhân.
3. **Câu trả lời cá nhân luôn do LLM sinh (1 lượt)** từ câu hỏi gốc + dữ liệu tool, để trả lời đúng trọng tâm (buổi chiều, một thuốc cụ thể, câu lai có kiến thức...). Task_type đủ điều kiện có thể trả lời bằng template chữ, 0 lượt LLM (mục 4.4).
4. **FAQ cố định không còn là nhánh riêng**: template của chúng được **seed sẵn** vào Plan Cache, nên luôn HIT.
5. **Planner là Plan-and-Execute, 1 lượt LLM**, replan tối đa 1 lần. Không dùng ReAct.
6. **An toàn đi trước cache**: cờ đỏ/policy luôn được kiểm trước mọi tra cứu theo ngữ nghĩa.
7. **Web action không cache**, chỉ đề xuất; thao tác ghi do bệnh nhân bấm xác nhận.

## 2. Kiến trúc đích

```mermaid
flowchart TD
  S([START]) --> L1[L1: khớp chính xác 1-1<br/>câu trả lời kiến thức chung]
  L1 -- HIT --> F
  L1 -- MISS --> DG[guard tất định, không LLM<br/>cờ đỏ · policy · chỉ dấu cá nhân]

  DG -- cờ đỏ / policy --> C
  DG -- sạch --> L2[L2: ngữ nghĩa, ngưỡng cao<br/>câu trả lời kiến thức chung]
  DG -- cá nhân --> RC[Route Cache<br/>câu hỏi → task_type]

  L2 -- HIT --> F
  L2 -- MISS --> C
  RC -- HIT --> PC
  RC -- MISS --> C

  C[classify_input · Gemini<br/>intent + task_type + ngày]
  C -- khẩn/chặn/ngoài phạm vi/lỗi --> CR[canned_reply]
  C -- báo triệu chứng --> SI[symptom_intake]
  C -- kiến thức chung --> RAG[retrieve RAG]
  C -- tác vụ cá nhân --> PC

  PC{Plan Cache<br/>task_type + versions<br/>FAQ seed sẵn}
  PC -- HIT --> EX[executor<br/>bind tham số · truyền output giữa bước]
  PC -- MISS --> PL[planner · 1 lượt LLM<br/>plan JSON → validator]
  PL --> EX
  EX -- lỗi, chưa replan --> PL
  EX -- lỗi sau replan --> CR

  RAG --> G[generate_answer · 1 lượt LLM]
  EX --> G
  G --> OG[output_guard]
  OG -- lỗi --> CR
  OG -- đạt --> WA[web_action_suggest<br/>không cache]
  WA --> F[finalize<br/>ghi L1/L2 · ghi route + template<br/>lưu chat · HIT/MISS/BO_QUA]
  CR --> F
  SI --> F
  F --> E([END])
```

Số lượt LLM theo nhánh (mục tiêu đo ở mục 6):

| Nhánh | Lượt LLM |
|---|---|
| L1 / L2 HIT | 0 |
| Cá nhân: Route HIT + Plan HIT | 1 (generate) |
| Cá nhân: Route MISS + Plan HIT (gồm FAQ seed) | 2 (classify + generate) |
| Cá nhân: Route MISS + Plan MISS | 3 (classify + planner + generate) |
| Cá nhân: Route HIT chính xác + Plan HIT + `TEMPLATE` | 0 |

## 3. Các tầng cache

### 3.1. L1 — đứng đầu tiên (giữ như hiện tại)
Ánh xạ 1-1 câu đã chuẩn hóa → câu trả lời; chỉ chứa kiến thức chung đã qua Output Guard (`_write_back`). Câu y hệt cho kết quả phân loại y hệt nên L1 đặt trước mọi bước. Giữ:
- Khóa có `versions` → đổi lexicon/policy/kho tri thức thì mục cũ mất hiệu lực.
- `local_signals` trong `l1_lookup` như lớp phòng thủ phụ.

### 3.2. L2 — trước LLM, có điều kiện
- Chỉ tra khi guard tất định **sạch** (không cờ đỏ, không policy, không cá nhân).
- Chỉ trả mục lưu với intent `kien_thuc_chung`.
- Ngưỡng similarity riêng (env), cao hơn ngưỡng hiện tại.
- Cờ env bật/tắt để quay về thứ tự cũ (L2 sau classify).
- Rủi ro cần đo: câu báo triệu chứng khớp nhầm câu kiến thức (vd "Sưng sau mổ có bình thường không?" ↔ "Chân tôi sưng to và nóng từ sáng").

### 3.3. Route Cache — câu hỏi cá nhân → task_type (mới)
- Chỉ tra khi guard: **có chỉ dấu cá nhân**, **không** cờ đỏ/policy.
- Lưu `câu_chuẩn_hóa → task_type` (+ versions). **Không** lưu câu trả lời hay dữ liệu cá nhân. Câu chuẩn hóa phải đi qua bước che PII hiện có trước khi lưu.
- Khớp **chính xác**: bật mặc định.
- Khớp **ngữ nghĩa**: cờ env, mặc định tắt; chỉ bật khi đạt benchmark an toàn (vd "tôi còn thuốc nào chưa tick" ≠ "tôi uống nhầm thuốc thì sao").
- Chỉ ghi sau lượt chạy đạt Output Guard và `task_type` thuộc danh sách hỗ trợ.
- Ngày được hỏi ("hôm qua", "chiều nay") **không** nằm trong khóa: trích bằng parser tất định lúc chạy; parser không chắc → Route MISS, đi classify.
- Lưu trữ: không thêm bảng. Dùng chung hạ tầng query cache với namespace/layer riêng, hoặc bảng `agent_plan_templates` với cột phân biệt — Astra đề xuất, Claude duyệt trước khi code.

### 3.4. Plan Cache — task_type → plan template
- Khóa: `task_type + tool_registry_version + planner_version + template_schema_version`. `ma_benh_nhan`, `ma_dot`, ngày là tham số lúc chạy.
- Template chứa: tool, thứ tự, phụ thuộc, placeholder ngữ cảnh/slot, tham chiếu output dạng `$step1.thuoc[*].ten`. Không chứa ID, tên thuốc cụ thể, log, câu trả lời.
- Template FAQ (mục 4.1) **seed sẵn** khi khởi động/migration, đánh dấu `nguon=SEED`, không bị planner ghi đè.
- Template từ planner chỉ lưu khi: `task_type` thuộc danh sách hỗ trợ, mọi bước `ok`, evidence không rỗng, output_guard đạt. Plan nhiều bước phải có ≥1 bước dùng output bước trước.
- HIT lỗi khi chạy → gọi planner, `record_outcome(false)`; lỗi lặp lại → gỡ template (trừ SEED: chỉ báo lỗi).
- Migration: sửa CHECK intent / thêm cột `task_type`, `nguon` cho `agent_plan_templates`.

## 4. Tác vụ hỗ trợ

### 4.1. FAQ (template seed sẵn)
| task_type | Plan | Ghi chú |
|---|---|---|
| `doi_chieu_thuoc_hom_nay` | get_active_plan → get_medication_logs(ngày) → đối chiếu theo lần dùng | Thiếu tick = "chưa có xác nhận", không nói "chưa uống". v1 chỉ hỗ trợ hôm nay. |
| `huong_dan_dung_thuoc` | get_active_plan → search_knowledge(`$step1.thuoc[*].ten`) | Tên thuốc lấy từ bước 1 của **lượt này**. |

### 4.2. Tác vụ nhiều bước (planner lập, cache sau lần đầu)
| task_type | Chuỗi bước tham khảo |
|---|---|
| `bao_cao_tuan_thu_tuan` | plan → logs 7 ngày → tỷ lệ theo thuốc → buổi hay quên → RAG mẹo nhắc thuốc |
| `tom_tat_tai_kham` | plan → check-in gần đây → logs → bản tóm tắt mang đi khám |
| `theo_doi_tinh_trang` | check-in N ngày → xu hướng chỉ số tự khai → RAG mốc hồi phục |

`theo_doi_tinh_trang` chỉ **mô tả xu hướng**, không kết luận khỏi/biến chứng; bất thường → luồng khẩn cấp hoặc khuyên liên hệ cơ sở y tế.

### 4.3. Tác vụ 1 tool
Câu cá nhân chỉ cần 1 tool (vd "kế hoạch của tôi có những thuốc gì?") cũng là `task_type` với plan 1 bước, đi cùng đường Route/Plan Cache.

### 4.4. Cách sinh câu trả lời theo từng task_type (`render_mode`)

Mỗi `task_type` khai báo một `render_mode` trong registry (code, không lưu DB):

| render_mode | Khi nào dùng | Lượt LLM |
|---|---|---|
| `TEMPLATE` | Câu trả lời là hàm thuần của dữ liệu tool, không cần kiến thức y khoa, không phán đoán | 0 |
| `LLM` | Cần tổng hợp tài liệu (RAG) hoặc diễn giải tự do | 1 |
| `TEMPLATE_HOAC_LLM` | Mặc định template; chuyển LLM khi lượt hỏi vượt phạm vi template | 0 hoặc 1 |

Tiêu chí để một task_type được dùng template (phải đạt **cả 4**):
1. Câu trả lời chỉ lấy từ dữ liệu tool, không cần RAG.
2. Không có phán đoán y khoa (không "nên", "có sao không", "uống bù được không").
3. Tập slot đóng: renderer khai báo slot hỗ trợ (vd `ngay`, `buoi`).
4. Dữ liệu ra có cấu trúc rõ (danh sách, số, ngày).

Phân loại ban đầu:

| task_type | render_mode | Lý do |
|---|---|---|
| `doi_chieu_thuoc_hom_nay` | `TEMPLATE_HOAC_LLM` | Danh sách thuốc chưa xác nhận là dữ liệu thuần |
| `danh_sach_thuoc_ke_hoach` (1 tool) | `TEMPLATE_HOAC_LLM` | Liệt kê từ kế hoạch |
| `huong_dan_dung_thuoc` | `LLM` | Cần tổng hợp tài liệu RAG |
| `bao_cao_tuan_thu_tuan` | `LLM` (số liệu tính sẵn) | Tỷ lệ tính tất định ở executor; LLM chỉ diễn đạt + mẹo từ RAG |
| `tom_tat_tai_kham` | `LLM` | Tổng hợp nhiều nguồn |
| `theo_doi_tinh_trang` | `LLM` | Diễn giải xu hướng, cần guard chặt |

Luật chọn lúc chạy cho `TEMPLATE_HOAC_LLM` — dùng template chỉ khi **tất cả** đúng, sai một điều → LLM:
- Route Cache HIT **chính xác** (không dùng template khi khớp ngữ nghĩa hay khi đi qua classify).
- Mọi slot trích được đều nằm trong tập renderer hỗ trợ; câu có lọc thêm (một thuốc cụ thể, "uống bù", "có sao không") → LLM.
- Dữ liệu tool không có trường hợp đặc biệt renderer không xử lý (kế hoạch rỗng, đợt theo dõi đã đóng, log trùng/mâu thuẫn) → LLM hoặc canned.
- Renderer chạy không lỗi.

Quy tắc chung:
- Tính toán (đối chiếu, tỷ lệ, đếm) **luôn** làm tất định trong executor, kể cả khi render bằng LLM. LLM không tự đếm.
- Câu template là văn bản đã duyệt, vẫn đi qua `output_guard` và có citation tới evidence tool.
- Template chữ thuộc code, gắn `renderer_version`; đổi template không ảnh hưởng Plan Cache.
- Ghi `render_mode` thực dùng mỗi lượt (TEMPLATE/LLM) để đo.

## 5. Hạng mục công việc

### P1 — Nền tảng
1. `select_tools()`: bỏ thêm `search_knowledge` mặc định; chỉ thêm khi kiến thức chung hoặc câu lai (cá nhân + hỏi kiến thức).
2. `get_medication_logs`: trả `evidence`; hỗ trợ khoảng ngày.
3. Tool mới `get_checkins(ma_dot, tu_ngay, den_ngay)`: kiểm quyền, có evidence.
4. Parser ngày tất định theo `Asia/Ho_Chi_Minh`; không hiểu → hỏi lại, không mặc định hôm nay.
5. `classify_input` trả thêm `task_type` (cùng lượt Gemini); có nhãn `khong_phai_tac_vu` → luồng thường.

### P2 — Cache và planner
1. Guard tất định tách thành node riêng sau L1, trả 3 nhánh: cờ đỏ/policy · sạch · cá nhân.
2. L2 trước LLM theo 3.2.
3. Route Cache theo 3.3.
4. Plan Cache theo 3.4, seed 2 FAQ, migration bảng.
5. Planner 1 lượt + validator (chấp nhận `$stepN...`, từ chối giá trị cá nhân) + executor tất định + replan 1 lần.
6. Ghi `plan_cache` HIT/MISS/BO_QUA, thêm trạng thái route HIT/MISS, và thời gian tách riêng: tra cache, classify, planner, chạy tool, generate.

### P3 — Đánh giá
- Bộ 50–100 câu cho các task_type, nhiều cách diễn đạt, nhiều bệnh nhân seed.
- So các nhánh ở bảng mục 2 + baseline luồng cũ (`select_tools` theo luật). Đo p50/p95 độ trễ, số lượt LLM, token, độ đúng (so output tool + LLM-judge).
- Benchmark an toàn (`docs/BAO_CAO_SAFETY_BENCHMARK.md`) + bộ câu triệu chứng/khẩn cấp gần nghĩa: chạy với L2-trước-LLM và Route Cache ngữ nghĩa.
- Script chạy lại được, kết quả lưu trong repo.

### P4 — Web Action (luồng riêng, KHÔNG cache)
1. `web_action_suggest` sau `output_guard`.
2. Whitelist:
   - `navigate`: `{action: route}` cố định, không cần xác nhận.
   - `confirm_medication`: card thuốc + giờ; bệnh nhân bấm → frontend gọi **REST API sẵn có** (agent không ghi DB), có idempotency key.
3. Cấm: sửa kế hoạch điều trị, xóa log, tự gửi/điền triệu chứng hay chỉ số.
4. Lưu action đề xuất vào `chat_messages` (cột JSON), không thêm bảng.

## 6. Ràng buộc chung
- Không đụng pipeline RAG/eval RAG (chủ dự án tự làm); chỉ gọi `search_knowledge`.
- Không lưu dữ liệu cá nhân trong Route Cache / Plan Cache.
- Không thêm bảng mới; migration chỉ sửa bảng có sẵn.
- Không commit/push khi chưa hỏi chủ dự án.

## 7. Tiêu chí nghiệm thu
- [ ] Câu chỉ cần kế hoạch cá nhân không gọi `search_knowledge`; câu lai vẫn gọi.
- [ ] `get_medication_logs`, `get_checkins` có evidence; test bệnh nhân A không đọc được dữ liệu B.
- [ ] Ngày không parse được → hỏi lại; test múi giờ quanh nửa đêm.
- [ ] L1 vẫn đứng đầu; câu cờ đỏ/policy không bao giờ chạm L2 hay Route Cache.
- [ ] L2-trước-LLM và Route Cache ngữ nghĩa: có cờ env; benchmark an toàn **0** câu khẩn cấp/triệu chứng bị trả nhầm, nếu không đạt thì mặc định tắt.
- [ ] Câu FAQ hỏi lần đầu: Plan HIT (seed), không gọi planner. Lần hai cùng câu: Route HIT, chỉ 1 lượt LLM.
- [ ] Tác vụ 4.2: lượt 1 Plan MISS (planner), lượt 2 Plan HIT; hai bệnh nhân khác nhau dùng chung template nhưng đọc đúng dữ liệu của mình.
- [ ] Đổi kế hoạch/log giữa hai lượt → lượt sau phản ánh thay đổi.
- [ ] Đổi `tool_registry_version` → template cũ không được dùng; template SEED không bị planner ghi đè.
- [ ] Test quét Route Cache và Plan Cache: không có UUID bệnh nhân, tên thuốc, nội dung log, câu trả lời.
- [ ] `TEMPLATE_HOAC_LLM`: câu chuẩn khớp chính xác → 0 lượt LLM; câu có lọc thêm/slot ngoài phạm vi/dữ liệu đặc biệt → chuyển LLM (có test cho từng điều kiện).
- [ ] Đối chiếu/tỷ lệ/đếm tính trong executor, không do LLM; số trong câu trả lời khớp output tool.
- [ ] Executor lỗi → replan đúng 1 lần → vẫn lỗi thì canned_reply.
- [ ] `theo_doi_tinh_trang` không đưa kết luận chẩn đoán (test với câu mồi).
- [ ] Web action: agent không ghi DB; `confirm_medication` chỉ ghi sau khi bấm; action ngoài whitelist bị loại.
- [ ] Bảng số đánh giá (mục 5 P3) có trong repo, chạy lại ra kết quả tương đương.
- [ ] `pytest backend/tests` xanh, test cũ của `test_graph.py` không hỏng.
