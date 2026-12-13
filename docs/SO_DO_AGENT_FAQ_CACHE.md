# Sơ đồ agent: L1 → classify → L2 theo intent

Sơ đồ chia 3 phần. Phần A định tuyến; phần B thực thi Template / Plan / Action; phần C là các nhánh còn lại sau classify.
Mọi lỗi (tool, tài liệu, LLM, output_guard) đều về `canned_reply` — xem bảng "Xử lý lỗi", không vẽ thành mũi tên.

Nguyên tắc: **mọi câu không khớp nguyên văn đều qua bước phân loại ý định (classify) trước khi chạm cache ngữ nghĩa.**
L2 không còn là cổng trước LLM; nó chỉ tìm entry *trong* intent mà classify đã chọn.

### Sơ đồ tổng

```mermaid
%%{init: {"flowchart": {"curve": "linear", "nodeSpacing": 40, "rankSpacing": 50}}}%%
flowchart TD
  S([Câu hỏi]) --> L1{"① L1<br/>khớp nguyên văn"}
  L1 -- MISS --> C["② classify<br/>gpt-4o-mini + cờ đỏ"]
  C -- "khẩn / chặn /<br/>ngoài phạm vi" --> CR["canned_reply<br/>0 LLM"]
  C -- "báo triệu chứng" --> SI["symptom_intake<br/>gpt-4o-mini"]
  C -- "kiến thức /<br/>cá nhân" --> L2{"③ L2<br/>cosine ≥ 0.82"}

  L1 -- answer --> ANS["Answer đã duyệt<br/>0 LLM"]
  L2 -- "HIT answer" --> ANS

  L1 -- "template / plan" --> R{"Task"}
  L2 -- "HIT task" --> R
  R -- TEMPLATE --> T["Tool + điền mẫu<br/>0 LLM"]
  R -- PLAN --> P["Tool + soạn câu<br/>gemini-3.7-flash"]
  R -- ACTION --> A["Thẻ thao tác<br/>0 LLM"]

  L2 -- "MISS kiến thức" --> RAG["RAG<br/>retrieve + generate<br/>gemini-3.7-flash"]
  L2 -- "MISS cá nhân" --> PL["④ Planner (agent)<br/>tự chọn tool chỉ-đọc<br/>+ soạn câu, gemini-3.7-flash"]

  T --> OG["output_guard"]
  P --> OG
  RAG --> OG
  PL --> OG
```

- Mọi lỗi (tool, tài liệu, LLM, output_guard không đạt) → `canned_reply`; không vẽ thành mũi tên.
- TEMPLATE qua output_guard nhưng bỏ bước OUT-GROUNDING; PLAN, RAG, planner giữ đủ.
- Nhánh planner luôn kèm menu nút gợi ý; bấm nút = gửi câu seed → trúng L1.
- Bấm thẻ thao tác → frontend gọi REST API kèm idempotency key.
- Mọi nhánh kết thúc ở `finalize`: lưu chat, không ghi cache.

Các phần A, B, C bên dưới là sơ đồ chi tiết từng đoạn.

### A. Định tuyến

```mermaid
flowchart TD
  S([Câu hỏi]) --> L1{"① L1<br/>khớp nguyên văn"}
  L1 -- answer --> ANS[["Trả answer"]]
  L1 -- "template / plan" --> B[["Phần B"]]
  L1 -- MISS --> C["② classify_input<br/>LLM gpt-4o-mini phân loại ý định<br/>+ từ khóa cờ đỏ"]

  C -- "kiến thức chung /<br/>cá nhân / thao tác" --> L2{"③ L2: cosine ≥ 0.82<br/>chỉ tìm entry đúng loại với intent"}
  L2 -- "HIT answer" --> ANS
  L2 -- "HIT template / plan / action" --> B
  L2 -- "MISS (kiến thức chung)" --> RAG[["Phần C: RAG"]]
  L2 -- "MISS (cá nhân)" --> PL["④ Planner (agent)<br/>tự chọn tool chỉ-đọc → LLM soạn câu<br/>+ menu nút gợi ý"]

  C -- "khẩn / triệu chứng /<br/>chặn / ngoài phạm vi" --> CC[["Phần C"]]
```

L2 tra một chỉ mục duy nhất; intent của classify chỉ quyết định lọc loại entry: kiến thức chung → entry answer, cá nhân → seed template / plan / action.

**Ngưỡng L2 là ngưỡng gì:** câu hỏi và từng câu seed được nhúng thành vector bằng `BAAI/bge-m3`, rồi so độ tương đồng cosine (0 → 1). L2 lấy seed gần nhất; HIT nếu cosine đạt ngưỡng, dưới ngưỡng là MISS.
Cả hai nhánh dùng chung một ngưỡng 0.82 (`CACHE_L2_THRESHOLD`, đã chỉnh trên tập dev của cache benchmark).

**Cài đặt:** seed lưu ở `backend/src/modules/cache/seeds.json`, nạp vào bộ nhớ (`SeedCache`), nhúng lười một lần bằng bge-m3; không dùng Redis / pgvector trong luồng chat, không ghi thêm. Bật bằng `CACHE_ENABLED=true`.
- ANSWER khi HIT L2 còn qua Guard v3 (thực thể / cực tính), như cấu hình B1 của benchmark.
- Seed cá nhân gắn mốc thời gian (hôm nay / tuần này): câu nêu mốc khác ("hôm qua", "tuần trước") bị bỏ HIT bằng luật tất định rồi đi planner (`nodes.time_shifted`).

**Đo nhánh cá nhân qua code thật** (`tests/eval/run_no_llm_seedcache.py`, giả định intent đúng, câu tổng hợp do AI viết):
| | Có task: đúng / MISS / sai | Ngoài danh sách bị kéo vào |
|---|---|---|
| Trước (seed cũ, không luật thời gian) | 40 / 8 / 3 trên 51 | 5 / 48 |
| Sau (thêm biến thể ACTION + luật thời gian) | 45 / 4 / 2 trên 51 | 2 / 48 |

Biến thể ACTION được viết sau khi đã xem câu thử (không chép nguyên văn), nên số của nhóm ACTION có thể lạc quan.

**Nút bấm:**
- Khung chat luôn có bảng "Câu hỏi thường gặp" (FAQ).
- Câu cá nhân bị MISS: sau câu trả lời của planner (hoặc canned_reply nếu lỗi) luôn kèm menu khoảng 8 thao tác được hỗ trợ.

Mỗi nút gửi đúng câu seed nguyên văn, nên trúng L1: 0 LLM, trả gần như tức thì. Nút action gửi thẳng `action_type`, vì action không nằm trong L1.

### B. Thực thi Template / Plan / Action (không RAG, không ghi DB)

```mermaid
flowchart LR
  R{Loại} -- TEMPLATE --> T["Tool + điền mẫu<br/>0 LLM"] --> OG[output_guard]
  R -- PLAN --> P["Tool + LLM soạn câu<br/>gemini-3.7-flash"] --> OG
  R -- ACTION --> A["Thẻ thao tác<br/>0 LLM"]
  OG --> F([Trả lời])
  A --> F
```

- Template / Plan vào từ L1 hoặc classify → L2. Action chỉ vào qua classify → L2 (không có trong L1).
- Câu template bỏ qua kiểm tra OUT-GROUNDING (số liệu tính từ DB, không có câu nguồn để so).
- Bấm thẻ thao tác → frontend gọi REST API kèm idempotency key.

**Model LLM** (cấu hình hiện tại, qua OpenRouter):
- Bước dễ, trả JSON ngắn (classify, trích triệu chứng): `openai/gpt-4o-mini` (`LLM_FAST_MODEL`, mặc định trong code).
- Bước viết câu trả lời (generate_answer, PLAN): `google/gemini-3.7-flash` (`OPENROUTER_MODEL` trong `.env`). OpenRouter lỗi thì chuyển sang Gemini API trực tiếp: `gemini-3.5-flash`.
- PLAN chưa nối vào orchestrator; model ghi ở trên là dự kiến, dùng chung đường generate.

### C. Các nhánh còn lại sau classify

```mermaid
flowchart LR
  C(["Kết quả classify<br/>từ phần A (không gọi lại)"]) -- "khẩn / chặn / ngoài phạm vi" --> CR[canned_reply]
  C -- "báo triệu chứng" --> SI["symptom_intake<br/>LLM gpt-4o-mini trích triệu chứng"]
  C -- "kiến thức chung, L2 MISS" --> RAG["retrieve tài liệu"] --> GEN["generate_answer<br/>LLM gemini-3.7-flash"] --> OG[output_guard]
  CR --> F([finalize])
  SI --> F
  OG --> F
```

### Xử lý lỗi

| Chỗ lỗi | Đi về |
|---|---|
| Executor lỗi / bệnh nhân chưa có kế hoạch | `canned_reply` (fallback) |
| Không có tài liệu phù hợp | `canned_reply` (fallback) |
| LLM lỗi (kể cả classify) | `canned_reply` (fallback) |
| output_guard không đạt | `canned_reply` (fallback) |
| output_guard báo rescreen | `canned_reply` (mời báo triệu chứng) |

`finalize`: lưu chat, **không ghi cache**.

## Lượt LLM theo nhánh

| Nhánh | Lượt LLM |
|---|---|
| L1 → answer / TEMPLATE | 0 |
| L1 → PLAN | 1 |
| classify → L2 → answer | 1 |
| classify → L2 → TEMPLATE / ACTION | 1 |
| classify → L2 → PLAN | 2 |
| classify → L2 MISS → RAG | 2 |
| classify → L2 MISS cá nhân → planner → soạn câu | 3 |
| classify → khẩn / chặn / triệu chứng | 1 (+ trích triệu chứng nếu có) |
| bấm nút FAQ / gợi ý (→ L1, hoặc action trực tiếp) | 0 |

Thời gian tham khảo (`cache_speed`, gpt-4o-mini):
- Một lượt classify: khoảng 2 s.
- Classify rồi trúng L2: p50 khoảng 1,5 s.
- RAG đầy đủ: khoảng 7 s.

## Entry trong cache (đều seed sẵn, không tự sinh)

| Loại | Lưu gì | L1 | L2 | Ví dụ |
|---|---|---|---|---|
| answer | câu trả lời kiến thức chung đã duyệt | có | sau classify = kiến thức chung | "hen phế quản có lây không" |
| TEMPLATE | chỉ `task_type` | có | sau classify = cá nhân | "hôm nay tôi còn thiếu thuốc nào" → `thuoc_con_thieu_hom_nay` |
| PLAN | chỉ `task_type` | có | sau classify = cá nhân | "tóm tắt tuần này tôi uống thuốc thế nào" → `bao_cao_tuan_thu_tuan` |
| ACTION | chỉ `action_type` | **không** | sau classify = cá nhân | "ghi nhận tôi uống thuốc rồi" → `xac_nhan_uong_thuoc` |

Entry cá nhân không lưu câu trả lời hay dữ liệu bệnh nhân; dữ liệu luôn lấy mới từ tool ở mỗi lượt.

## Action (thao tác web)

- **Không nằm trong L1.** Câu thao tác luôn qua classify trước.
  - Lý do: câu thao tác thường ngắn và dễ dính triệu chứng ("uống thuốc rồi mà vẫn khó thở", "mở check-in, nay tức ngực quá").
  - Classify xếp những câu như vậy vào triệu chứng hoặc khẩn, nên chúng không thành action.
- Whitelist:
  - `navigate`: mở tab cố định (`plan`, `history`, `checkin`, `overview`; lấy từ `PatientDashboard.jsx`). Không cần xác nhận.
  - `xac_nhan_uong_thuoc`: executor lấy các liều hôm nay chưa ghi nhận rồi dựng thẻ liệt kê; bệnh nhân tick rồi bấm.
    - Không trích tên thuốc hay giờ từ câu chữ, nên dùng 0 lượt LLM.
- Agent **không ghi DB**. Chỉ khi bệnh nhân bấm, frontend mới gọi REST API sẵn có, kèm idempotency key.
- Cấm:
  - sửa kế hoạch
  - xóa log
  - tự điền triệu chứng hoặc chỉ số (triệu chứng luôn đi `symptom_intake`)

## Quy tắc

- **L1 đứng đầu, không qua guard.** Câu seed đã được duyệt sạch và khớp 1-1, nên câu có cờ đỏ không thể khớp.
- **L2 chỉ chạy sau classify, và lọc entry theo intent:**
  - kiến thức chung → chỉ so với answer
  - cá nhân → chỉ so với seed template / plan / action

  Nhờ vậy câu cá nhân không bao giờ nhận answer chung, và câu kiến thức không bao giờ kích hoạt thao tác.
- **Khi L2 MISS:**
  - kiến thức chung → RAG
  - cá nhân → **planner (phần agent)**: LLM tự chọn tool trong allowlist chỉ-đọc (kế hoạch, nhật ký thuốc, đợt điều trị), tối đa 3 bước; `ma_dot` lấy từ phiên, không lấy từ LLM; tool ngoài allowlist bị bỏ; planner lỗi → chọn tool theo luật. Câu trả lời qua output_guard đầy đủ (giữ OUT-GROUNDING), luôn kèm menu nút. Planner không được gọi action hay tool ghi.
  - Thiết kế lai: câu phổ biến đi đường cố định (L1/L2 seed, đo được, ít LLM); câu cá nhân ngoài danh sách để agent tự chọn tool.
- **Classify giữ nguyên prompt và kết quả đã đo**: LLM xếp câu vào 5 loại (khẩn, báo triệu chứng, cá nhân, kiến thức chung, ngoài phạm vi), kèm danh sách từ khóa cờ đỏ làm lưới an toàn.
  - Cờ đỏ khớp thì giữ mức khẩn, trừ khi LLM nêu rõ lý do không khẩn: phủ định, giả định, quá khứ, hoặc nói về người khác.
  - LLM lỗi hoặc không nêu lý do → giữ khẩn.
  - Vì sao cờ đỏ không đi thẳng ra cảnh báo khẩn: trên tập kiểm tra riêng (holdout) của bước classify có 26 câu dính cờ đỏ, trong đó 8 câu không khẩn ("ko tím môi", "nếu xịt mà ko đỡ", "hôm qua tím môi do lạnh"). LLM hạ mức đúng 5 câu.
- **Nguồn dữ liệu:** Template, Plan, Action chỉ dùng `get_active_plan`, `get_medication_logs`, `get_episode_info`; không dùng `search_knowledge`.
- **Lỗi:** mọi lỗi hoặc thiếu dữ liệu → `canned_reply` (fallback). Không để LLM tự xoay.
- **TEMPLATE qua output_guard với `require_grounding=False`.**
  - Lý do: số liệu được tính từ kế hoạch, log và giờ hiện tại, nên không có nguyên văn trong nguồn.
  - Bù lại, executor kiểm "không có con số nào ngoài data".
  - Các luật OUT-LEAK, OUT-DOSE-LEAK, OUT-MED-ALLOW, OUT-CITE, OUT-DISCLAIMER vẫn áp dụng.
  - PLAN và RAG (có LLM) luôn giữ OUT-GROUNDING.
- **Không ghi cache:** cache chỉ chứa nội dung seed; `finalize` không ghi câu trả lời mới vào L1 / L2.
- **Một ngưỡng L2 (0.82) cho cả hai nhánh**, không tách ngưỡng riêng cho seed cá nhân. Theo `Data/routing_eval/KET_QUA.md` (36 câu hợp lệ + 10 câu ngoài danh sách, câu tổng hợp):
  - 0.80: chọn đúng 33/36, MISS 0, chọn sai 3, 1/10 câu ngoài danh sách lọt vào.
  - 0.825: chọn đúng 32/36, MISS 1, chọn sai 3, 1/10 lọt vào.
  - 0.85: 9/36 câu hợp lệ bị MISS.
  - Hạ xuống 0.80 chỉ cứu thêm khoảng 1 câu, mà câu MISS vẫn còn menu nút. Không đáng để tách ngưỡng.
  - Chọn sai chỉ khiến người bệnh xem nhầm thông tin của chính mình (ví dụ thuốc thay vì lịch tái khám), sửa được bằng một lần bấm menu.

## Guard ② (regex trước L2): đã thử, không dùng trong luồng chính

Phiên bản trước đặt một guard regex (không LLM) giữa L1 và L2, để L2 chạy được trước classify.

Đo được (`docs/KET_QUA_GUARD2.md`):
- Recall câu phải chặn: 1.00 trên dev, nhưng 0.80 trên holdout.
- Regex policy có sẵn: 30/31 trên dev, 13/70 trên holdout.

Từ điển viết tay không tổng quát sang cách viết mới, trong khi lợi ích chỉ khoảng 2 s ở các câu trúng cache. Vì vậy chọn classify trước.

Code vẫn giữ làm thí nghiệm đối chứng (`guards/local_guard.py`, `symptom_mentions.py`, `risk_mentions.py`); orchestrator không gọi.
