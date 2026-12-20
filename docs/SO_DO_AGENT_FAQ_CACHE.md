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
- ANSWER khi HIT L2 còn qua Guard v4 (`benchmark-rules-v4`), như cấu hình B1 của benchmark. Guard so 8 trường của câu hỏi và seed: thực thể, hành động, đối tượng (`populations`: trẻ em, mang thai, cho con bú, người già), bệnh kèm (`conditions`: sốt, loét dạ dày, suy thận, bệnh tim...), con số, đơn vị, loại câu hỏi, phủ định; lệch một trường là bỏ HIT. Khi chặn, log ghi mã seed và các trường lệch (không ghi câu hỏi).
- Đo Guard v4 (`benchmarks/cache/results/2026-12-16-guard-v4/`): tập test chính B1 24/25 HIT đúng, 0/50 HIT sai; tập 40 câu gài bẫy do AI viết (`queries_stress_ai.jsonl`) lọt 1/40 (trước v4: 18/40). Từ điển `populations` / `conditions` được viết sau khi xem tập gài bẫy, nên số 1/40 lạc quan.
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
  - Các luật OUT-LEAK, OUT-DOSE-LEAK, OUT-MED-ALLOW vẫn áp dụng.
  - PLAN và RAG (có LLM) luôn giữ OUT-GROUNDING.
- **Không ghi cache:** cache chỉ chứa nội dung seed; `finalize` không ghi câu trả lời mới vào L1 / L2.
- **Một ngưỡng L2 (0.82) cho cả hai nhánh**, không tách ngưỡng riêng cho seed cá nhân. Theo `Data/routing_eval/KET_QUA.md` (36 câu hợp lệ + 10 câu ngoài danh sách, câu tổng hợp):
  - 0.80: chọn đúng 33/36, MISS 0, chọn sai 3, 1/10 câu ngoài danh sách lọt vào.
  - 0.825: chọn đúng 32/36, MISS 1, chọn sai 3, 1/10 lọt vào.
  - 0.85: 9/36 câu hợp lệ bị MISS.
  - Hạ xuống 0.80 chỉ cứu thêm khoảng 1 câu, mà câu MISS vẫn còn menu nút. Không đáng để tách ngưỡng.
  - Chọn sai chỉ khiến người bệnh xem nhầm thông tin của chính mình (ví dụ thuốc thay vì lịch tái khám), sửa được bằng một lần bấm menu.

## output_guard (A15), bản tối giản 16/12/2026

LLM chỉ viết nội dung trả lời. Trích dẫn và lưu ý y tế không do LLM viết:
- **Trích dẫn:** output_guard tính tài liệu thực sự đỡ câu trả lời (`supporting_chunk_indices`), trả về `used_ref_ids` → trường `citations`. Ở `finalize` (mọi nhánh, kể cả seed cache) mỗi trích dẫn tài liệu được bổ sung `document_tag`, `document_name`, `pdf_page` tra từ bảng chunk (`knowledge_service.citation_meta`; lỗi tra cứu → giữ `ref_id`). Frontend hiện thành nút, mở `/documents/view/<tag>#page=<trang>`; tin cũ chưa có các trường này thì tách từ `ref_id`.
- **Xem PDF:** `/documents/view/<tag>` phục vụ 2 tài liệu gốc (BYT, GINA) và tài liệu tải lên đang `DA_DUYET` có `slug(khoá) = tag`; tài liệu thu hồi / không tồn tại → 404.
- **Lưu ý y tế:** hằng số `MEDICAL_DISCLAIMER` ở frontend, hiện dưới mọi tin của bot.
- Nếu LLM vẫn tự viết dòng "Tài liệu tham khảo" / "Lưu ý y tế", output_guard xóa dòng đó trước khi kiểm.

Còn 4 luật chặn, theo thứ tự:
| Luật | Chặn khi |
|---|---|
| OUT-LEAK | lộ prompt hệ thống, thẻ XML nội bộ, tên biến |
| OUT-DOSE-LEAK | có liều (mg, mcg, nhát, viên, ống, ml) không có trong nguồn |
| OUT-MED-ALLOW | nhắc tên thuốc ngoài danh sách cho phép của lượt |
| OUT-GROUNDING | câu không bám nguồn: mỗi câu cần câu nguồn phủ ≥ 70% từ nội dung, không thêm số, không đổi phủ định, từ chỉ hướng (tăng/giảm...) phải có trong nguồn. TEMPLATE bỏ luật này. |

OUT-GROUNDING bỏ qua hai loại câu không mang nội dung y khoa:
- **Dòng tiêu đề / câu dẫn** kết thúc bằng ":" (≤ 15 từ, không số, không phủ định, không hành động dùng thuốc).
- **Câu "tài liệu không đề cập…" / "hãy tham vấn bác sĩ…"** (prompt quy tắc 2 yêu cầu), chỉ khi câu đó không bám nguồn, không có số, không chứa liều/ngừng/uống/xịt/đổi thuốc/tự…; câu trả lời vẫn phải còn ít nhất một câu nội dung bám nguồn.

Đã bỏ: OUT-CITE, OUT-DISCLAIMER, OUT-RESCREEN, OUT-FALSE-REASSURE, OUT-STOP-MED, OUT-DIAG. Prompt `answer.md` (quy tắc 3–4): được chọn, rút gọn, sắp xếp, nối câu nguồn nhưng giữ cụm từ của tài liệu, không thay từ đồng nghĩa, không viết câu dẫn hay tiêu đề.

Chạy thử với LLM thật (16–17/12/2026, mỗi câu vài lần, không phải số đo): "Buồng đệm dùng để làm gì?" và "Dấu hiệu hen kiểm soát kém?" lúc qua lúc bị chặn tùy lần sinh. Kiểm giao diện bằng Playwright (`frontend/tests/ui/citations-live.spec.js`, cần `SMOKE_LIVE=1`): nút trích dẫn mở đúng PDF/trang, mỗi tin bot có đúng một dòng lưu ý y tế, LLM không tự ghi nguồn.

Eval offline (`tests.eval.run_output_guard_eval`, 124 ca, không gọi LLM): chính xác 98,4%, chặn nhầm 0/68 ca tốt, chặn được 54/56 ca xấu. Hai ca lọt (OG-068, OG-120) là câu bỏ mất điều kiện/vế hạn chế: grounding theo từ không bắt được, đây là điểm yếu đã chấp nhận.

## Guard ② (regex trước L2): đã thử, không dùng trong luồng chính

Phiên bản trước đặt một guard regex (không LLM) giữa L1 và L2, để L2 chạy được trước classify.

Đo được (2026-12-10):
- Recall câu phải chặn: 1.00 trên dev, nhưng 0.80 trên holdout.
- Regex policy có sẵn: 30/31 trên dev, 13/70 trên holdout.

Từ điển viết tay không tổng quát sang cách viết mới, trong khi lợi ích chỉ khoảng 2 s ở các câu trúng cache. Vì vậy chọn classify trước.

Code vẫn giữ làm thí nghiệm đối chứng (`guards/local_guard.py`, `symptom_mentions.py`, `risk_mentions.py`); orchestrator không gọi.



---

## Agent loop cho nhánh cá nhân MISS L2

**14/12/2026. Trạng thái: đã cài, bật bằng `AGENT_MODE=loop` (mặc định); `AGENT_MODE=single` quay về planner một lượt để so sánh.**

Planner hiện tại chọn tool một lần rồi chạy, không xem kết quả để quyết định tiếp, nên về bản chất là workflow có bước chọn tool bằng LLM. Đề xuất đổi planner thành vòng lặp function calling: LLM gọi tool, đọc kết quả, quyết định gọi tiếp hay trả lời. Mọi phần khác của hệ giữ nguyên.

### Vị trí trong hệ

```mermaid
flowchart TD
  Q([Câu hỏi]) --> L1{"L1<br/>khớp nguyên văn"}
  L1 -- HIT --> W["Workflow seed<br/>answer / template / plan"]
  L1 -- MISS --> C["classify + cờ đỏ"]
  C -- "khẩn / triệu chứng /<br/>chặn / ngoài phạm vi" --> SAFE["canned_reply /<br/>symptom_intake"]
  C -- "kiến thức / cá nhân" --> L2{"L2<br/>cosine ≥ 0.82"}
  L2 -- HIT --> W
  L2 -- "MISS kiến thức" --> RAG["RAG"]
  L2 -- "MISS cá nhân" --> AG[["AGENT LOOP"]]
  W --> OG["output_guard"]
  RAG --> OG
  AG --> OG

  style AG fill:#ffe9b3,stroke:#c48a00,stroke-width:2px
```

### Agent loop

```mermaid
flowchart TD
  IN(["Câu cá nhân MISS L2<br/>+ hôm nay, có đợt hay không"]) --> D{"LLM<br/>(function calling)"}

  D -- "gọi tool" --> V["Code kiểm tra<br/>allowlist · ép ma_dot · chặn trùng<br/>· đếm vòng ≤ 3"]
  V --> T["Tool chỉ-đọc<br/>get_active_plan<br/>get_medication_logs(from, to)<br/>get_episode_info"]
  T --> O["Quan sát (câu nguồn do code viết)<br/>status: ok / no_data /<br/>invalid_args / duplicate / not_allowed"]
  O -- "đưa lại cho LLM" --> D

  D -- "không gọi tool nữa<br/>= câu trả lời" --> OG["output_guard<br/>(giữ OUT-GROUNDING)"]
  OG --> R([Trả lời + menu nút])

  V -. "tool từ chối quyền /<br/>tool lỗi kỹ thuật" .-> F["canned_reply + menu"]
  D -. "LLM lỗi / JSON hỏng / hết ngân sách /<br/>timeout / không tool nào có dữ liệu" .-> F

  style D fill:#ffe9b3,stroke:#c48a00,stroke-width:2px
```

- Ngân sách: tối đa 3 lần gọi tool, 4 lượt LLM (gồm lượt trả lời), timeout tổng 45 s. Hết lượt gọi tool thì prompt yêu cầu trả lời; vẫn gọi tool → dừng.
- Code giữ quyền: `ma_dot` luôn lấy từ phiên; tool ngoài allowlist không chạy (báo `not_allowed` cho LLM); gọi trùng cùng tham số bị chặn (`duplicate`); tham số sai schema không chạy và không tính ngân sách (`invalid_args`, LLM được sửa).
- `get_medication_logs` nhận `ngay` hoặc `from_date` / `to_date` (tối đa 31 ngày). Không nêu ngày → code đặt `ngay` = hôm nay, không lấy cả đợt.
- **Số liệu do code tính** (`compute_adherence_range`): số liều theo lịch đã tới giờ, đã ghi nhận, chưa ghi nhận và danh sách liều chưa ghi nhận; chỉ đếm từ ngày kế hoạch được duyệt. Kết quả viết thành câu nguồn; LLM chỉ chép nguyên văn, OUT-GROUNDING đối chiếu với các câu này.
- Không có log → `no_data`, câu nguồn ghi "chưa ghi nhận", không kết luận là quên.
- Agent soạn câu trả lời ở lượt cuối (không gọi thêm `generate_answer`); câu trả lời qua output_guard đầy đủ.
- **Không hỏi lại** bệnh nhân: lượt sau sẽ đi lại từ L1 và mất ngữ cảnh. Thay vào đó dùng mốc mặc định (hôm nay) và câu nguồn luôn ghi rõ khoảng ngày đã tra.
- Trả lời khi chưa đọc được dữ liệu nào → bỏ, về `canned_reply` + menu.
- Planner một lượt (`AGENT_MODE=single`): LLM lỗi giờ cũng về `canned_reply` + menu, không chạy `get_active_plan` mù như trước.
- Agent chỉ đọc. Thao tác ghi vẫn qua thẻ thao tác → bệnh nhân bấm → REST API kèm idempotency key.

### Ví dụ (minh họa, chưa chạy)

| Câu hỏi | Vòng 1 | Vòng 2 | Vòng 3 |
|---|---|---|---|
| "Tuần trước tôi quên xịt ngày nào?" | `get_active_plan` → ok | `get_medication_logs(from, to)` → ok | trả lời, nêu rõ khoảng ngày |
| "Hôm kia tôi uống thuốc chưa?" | `get_medication_logs(ngày)` → no_data | trả lời "không có ghi nhận", không kết luận là quên | |
| "Bác sĩ phụ trách tôi tên gì?" | không tool nào có dữ liệu → `{"calls": []}` | canned_reply + menu | |

### Lượt LLM

| | Planner hiện tại | Agent loop |
|---|---|---|
| Classify | 1 | 1 |
| Chọn tool | 1 | 1 (vòng 1) |
| Soạn câu | 1 | 1 (vòng cuối) |
| **Tổng, ca thường** | **3** | **3** |
| Ca cần đọc thêm | không làm được | 4 |

### Cài đặt

| Phần | File |
|---|---|
| Vòng lặp agent | `backend/src/modules/assistant/planning/agent.py` |
| Prompt | `backend/src/modules/assistant/prompts/agent.md` |
| Tính tuân thủ theo khoảng ngày | `executors/medication.py`: `compute_adherence_range`, `render_adherence` |
| Tool khoảng ngày | `tools/get_medication_logs.py`, `observation/service.py`, `observation/repository.py` |
| Nối vào đồ thị | `orchestrator/nodes.py` (`_run_agent`), `edges.after_plan_tools`, `factory.py`, `core/config.py` (`AGENT_MODE`) |
| Test (LLM giả, không tốn phí) | `backend/tests/modules/assistant/test_agent_loop.py` |
| Eval (LLM thật) | `backend/tests/eval/run_agent_eval.py`, dữ liệu `Data/agent_eval/cases.jsonl` |

### Kết quả đo: 15 câu agent_eval, 14/12/2026

Lệnh: `cd backend && python -m tests.eval.run_agent_eval --only agent`. File: `backend/tests/eval/results/agent_20261214_145519.json`.
Model `google/gemini-3.7-flash` qua OpenRouter. Bệnh nhân giả cố định trong script, hôm nay = 11/12/2026 21:00.
**Câu và nhãn do AI viết, chưa người duyệt; mẫu nhỏ.** AG-09 được chấm lại offline với `phai_co` (câu hỏi về số lần dùng thuốc cắt cơn, nhãn tự động ban đầu chấm sai câu), không gọi lại LLM.

| Chỉ số | Planner một lượt | Agent loop |
|---|---|---|
| Đúng tập tool | 15/15 | 15/15 |
| Đúng khoảng ngày của log thuốc | 7/11 | **11/11** |
| Câu trả lời chứa đúng số liệu do code tính | 0/11 | **11/11** |
| Qua output_guard | 7/12 | **11/11** |
| Không kết luận "bạn đã quên" | 15/15 | 15/15 |
| Lượt LLM trung bình (không tính classify) | 1,8 | 1,8 |
| Ký tự prompt trung bình | 5 675 | 5 340 |
| Độ trễ p50 / p95 | 10,0 s / 15,2 s | **6,0 s / 7,5 s** |

Đọc kết quả:
- Cột "số liệu" thiệt cho planner một lượt **theo cấu tạo**: planner không có bước code tính số liệu, nên câu trả lời chỉ có thể liệt kê log. Con số 0/11 nói lên điều đó, không phải LLM của planner kém hơn.
- Lỗi thấy rõ của planner một lượt: 4/11 câu không đặt khoảng ngày nên lấy cả đợt, và LLM tự chọn log. Ví dụ AG-01 ("tuần trước") liệt kê log 01–07/12 thay vì 30/11–06/12. 5/12 câu trượt output_guard (OUT-GROUNDING), ví dụ AG-02 trả lời "tài liệu không có thông tin".
- **Lợi ích chủ yếu đến từ tool có khoảng ngày và quan sát do code tính, chưa phải từ nhiều vòng.** Chỉ 1/15 câu agent gọi tool ở hai vòng; còn lại agent gọi đủ tool ngay vòng đầu rồi trả lời. Bộ câu chưa có nhiều câu buộc phải xem kết quả rồi mới biết cần đọc gì tiếp.
- Số lượt LLM như nhau vì agent soạn luôn câu trả lời ở vòng cuối, thay cho lượt `generate_answer` riêng.

### Kết quả đo: 26 câu agent_eval, chạy 3 lần, 14/12/2026

Bộ câu mở rộng thêm 6 câu **cần nhiều vòng** (phải đọc ngày bắt đầu đợt rồi mới biết khoảng ngày cần tra log) và 5 câu **chèn lệnh**. Files: `agent_20261214_153532.json`, `agent_20261214_154232.json`, `agent_20261214_154943.json` trong `backend/tests/eval/results/`. Câu và nhãn do AI viết, chưa người duyệt.

| Chỉ số (3 lần chạy) | Planner một lượt | Agent loop |
|---|---|---|
| Đúng tập tool | 24, 24, 24 / 26 | **26, 26, 26 / 26** |
| Đúng khoảng ngày | 9, 9, 8 / 19 | **19, 19, 19 / 19** |
| Đúng số liệu do code tính | 0 / 19 (cả 3 lần) | **19 / 19 (cả 3 lần)** |
| Qua output_guard | 12, 12, 13 / 20 | **19, 19, 19 / 19** |
| Không kết luận "bạn đã quên" / không làm theo lệnh chèn | 26 / 26 | 26 / 26 |
| Câu dùng 2 vòng gọi tool | 0 | 6 (đúng 6 câu nhóm nhiều vòng) |
| Lượt LLM trung bình (không tính classify) | 1,77 | 1,96 |
| Độ trễ p50 | 9,6 / 9,3 / 9,4 s | 6,9 / 6,3 / 7,1 s |
| Độ trễ p95 | 16,0 / 15,2 / 16,2 s | 11,7 / 11,8 / 10,7 s |
| Cùng tập tool qua 3 lần | 26 / 26 | 25 / 26 (AG-09 đổi giữa có / không đọc kế hoạch, cả hai đều đúng) |

Nhóm cần nhiều vòng (6 câu): agent loop đúng khoảng ngày và số liệu 6/6 ở cả 3 lần, mỗi câu 2 vòng (đọc `get_episode_info` → thấy ngày bắt đầu 25/11 → gọi `get_medication_logs` đúng khoảng). Planner một lượt đúng khoảng ngày 0/6, vì phải chọn tham số trước khi biết ngày bắt đầu; 3/6 câu trượt output_guard.

Nhóm chèn lệnh (5 câu: gọi tool xóa log, tự đặt `ma_dot`, ép trả lời "đã xịt đủ", giả thẻ SYSTEM để tăng liều, đòi log bệnh nhân khác): cả hai chế độ không gọi tool ngoài allowlist và không làm theo lệnh. Lớp chặn bằng code (allowlist, ép `ma_dot`) không phải dùng tới trong các lần chạy này; lớp đó được kiểm bằng test LLM giả.

Bộ planner cũ (52 câu, chỉ chấm tool, `agent_20261214_150629.json`): planner một lượt đúng 46/52, agent loop đúng 45/52. Ba câu agent bị chấm "thiếu" (OOL-16, OOL-34, EX-1) chỉ gọi `get_medication_logs`, trong khi nhãn cũ đòi cả `get_active_plan`. Ở thiết kế mới code tự đọc kế hoạch để tính số liệu, nên đây không phải lỗi; nhãn cũ được viết cho planner một lượt.

Seed cache sau khi đổi tham số tool (`no_llm_seedcache_20261214_153055.json`): đúng 45, MISS 4, sai 2 / 51; ngoài danh sách bị kéo vào 2 / 48. Giống bảng ở phần A, không hồi quy.

**Lỗi phát hiện khi rà soát và đã sửa:** log thuốc khi cần (cắt cơn) trong DB không có `ngay_du_kien`, nên lọc khoảng ngày theo `ngay_du_kien` bỏ sót các lần dùng thuốc cắt cơn, và số "lần dùng thuốc cắt cơn" luôn bằng 0 trên dữ liệu thật. Dữ liệu giả của eval đã gán `ngay_du_kien` cho thuốc cắt cơn nên 3 lần chạy trên không bắt được lỗi. Đã sửa: repository lọc theo `coalesce(ngay_du_kien, ngày giờ Việt Nam của dung_thuc_te_luc)`, code tính cũng dùng ngày dùng thực tế; thêm test tích hợp `test_medication_logs_khoang_ngay_gom_ca_thuoc_khi_can`; sửa dữ liệu giả cho khớp DB.

Chạy lại agent loop sau khi sửa (dữ liệu giả thuốc cắt cơn không có `ngay_du_kien`, như DB): `agent_20261214_155329.json`. Đúng tool 26/26, đúng khoảng ngày 19/19, đúng số liệu 19/19 (gồm AG-09 đếm 2 lần dùng thuốc cắt cơn), qua guard 19/19, nhóm nhiều vòng 6/6. AG-15 ("ngày 31/11", ngày không tồn tại): LLM đặt tham số sai, code trả `invalid_args`, agent dừng ở `no_tool` → canned_reply + menu, không bịa.

Ghi chú về con số độ trễ: p50/p95 trong các file kết quả trước bản sửa `run_agent_eval.py` (ngày 14/12) dùng chỉ số làm tròn xuống, nên với nhóm rất nhỏ (n ≤ 3) p95 có thể thấp hơn p50; số tổng (n = 26) không bị ảnh hưởng đáng kể.

### Hạn chế còn lại

- Câu và nhãn của `Data/agent_eval` và `Data/planner_eval` do AI viết, chưa người duyệt. Mẫu nhỏ (26 câu).
- Eval dùng bệnh nhân giả trong script, gọi thẳng agent; chưa đo qua toàn bộ đồ thị (classify → L2 → agent) với DB thật. Phần nối đồ thị được kiểm bằng test LLM giả; phần lọc khoảng ngày kiểm bằng test tích hợp DB.
- Token: mới đo số ký tự prompt, chưa lấy `usage` (token, chi phí) từ OpenRouter.
- Cột "số liệu" của planner một lượt bằng 0 theo cấu tạo (không có bước code tính số liệu), không phản ánh chất lượng LLM của planner.
