# ADR-001 — Quyết định kiến trúc Two-Layer Query Caching (Phương án A)

Ngày chốt: 29/11/2026 (Asia/Ho_Chi_Minh).

Trạng thái: **Đã chốt kiến trúc (Phương án A), áp dụng cho bản xây lại** — chưa triển khai vào mã nguồn. Không chỉ là tối ưu code cũ và không hoãn ngầm sang sau MVP. `CACHE_ENABLED` mặc định tắt đến khi các gate và đánh giá an toàn của ADR đạt; đây là điều kiện bật tính năng, không phải đổi trạng thái quyết định.

Phạm vi đồng bộ: [C2](../C4Architecture/C2-CONTAINER.md), [C3](../C4Architecture/C3-COMPONENT.md), [DB](../DATABASE_DESIGN.md) và [Data Flow](../DATA_FLOW.md). Các tên hàm/mô hình code cũ dưới đây là nguồn tham khảo; bản xây lại tuân theo trách nhiệm module mới A09/A12–A16 và registry A10. L2 dùng bảng `query_cache_entries` mới (lưu danh sách nguồn ngay trong cột `source_snapshot jsonb`), tách logic khỏi `medical_knowledge_chunks` giữ nguyên; không nạp cache vào bảng tri thức cũ.

Tham chiếu: [Phạm vi (01-SCOPE)](../01-SCOPE.md), [Chức năng (02-FEATURES)](../02-FEATURES.md), [Use cases và BR (03-USE_CASES)](../03-USE_CASES.md), [Luồng dữ liệu (DATA_FLOW)](../DATA_FLOW.md), [Safety Release Freeze](../../docs/SAFETY_RELEASE_FREEZE.md).

---

## 1. Bối cảnh và vấn đề

Luồng hỏi đáp RAG hiện tại ([AftercareRAGService](../../backend/app/rag/service.py), [graph.py](../../backend/app/orchestration/graph.py), [PgVectorRetriever](../../backend/app/rag/retriever/retriever.py)) phải chạy đầy đủ Dense Retrieval (`BAAI/bge-m3`, 1024 chiều) + BM25 + RRF + Cross-Encoder Rerank (`BAAI/bge-reranker-base`) + gọi LLM cho mọi câu hỏi `NORMAL` + `ALLOW`, kể cả các câu hỏi kiến thức chăm sóc hen phổ thông lặp lại nhiều lần.

Tuy nhiên, trong bối cảnh y tế sau xuất viện, việc đưa cache vào trước RAG tiềm ẩn bốn rủi ro nghiêm trọng:

1. **Xung đột với tầng an toàn đầu vào:** Nếu đặt LLM Query Rewriting hoặc tra cache trước `safety_triage` / `policy_guard`, các ca `RED_ZONE` / `YELLOW_ZONE` có thể vô tình kích hoạt LLM (vi phạm `INV-2` và tiêu chí phát hành trong [SAFETY_RELEASE_FREEZE.md](../../docs/SAFETY_RELEASE_FREEZE.md)), hoặc làm lọt PII trước khi qua `PIIRedactor` (`INV-6`), hoặc bỏ qua nhánh `finalize` → `audit` (`INV-7`).
2. **Nhầm `NORMAL` với "an toàn để cache chung":** Hiện tại [SymptomScreenerEngine](../../backend/app/clinical_agents/screener/symptom_screener.py) chỉ là rule-based tìm cờ đỏ/vàng. Một câu được phân loại `NORMAL` vẫn có thể mang tình trạng cá nhân hoặc phụ thuộc hồ sơ/kế hoạch điều trị (*"em hơi ho từ tối qua"*, *"thuốc của em còn mấy nhát"*).
3. **Ngoài phân phối của NLI trên câu hỏi ngắn:** Các model NLI (như `mDeBERTa-XNLI`) được huấn luyện trên cặp câu khẳng định; khi áp trực tiếp lên câu hỏi ngắn có thể cho điểm entailment cao với hai câu khác ý (*"dùng spacer thế nào"* vs *"có cần dùng spacer không"*).
4. **Rò rỉ cá nhân hóa và trôi phiên bản guard:** Câu trả lời đã cache có thể phụ thuộc `profile`/`history` của lượt tạo cache ban đầu, hoặc không còn hợp lệ sau khi sửa chunk tri thức hay cập nhật quy tắc `OutputPolicyGuard`.

---

## 2. Quyết định kiến trúc (Phương án A)

Hệ thống áp dụng **Two-Layer Query Caching theo Phương án A**, đặt **sau** chuỗi kiểm tra tất định `load_context` → `sanitize_input` → `safety_triage` → `session_lock_check` → `policy_guard`. Tầng cache **chỉ phục vụ các câu hỏi kiến thức chung thuộc Whitelist Intent**, với thứ tự tối ưu: **Pre-filter tất định → L1 Redis → (nếu L1 MISS mới embed `BGE-M3`) → Whitelist Intent Gate → L2 `pgvector`**.

### Phân vai hạ tầng (Phương án A)

| Tầng | Công nghệ chọn | Dữ liệu lưu trữ | Vai trò & Lý do |
|---|---|---|---|
| **L1 — Exact Match** | **Redis** (`redis:7-alpine`) | `normalized_query_hash` → `{cache_entry_id, response, citations, chunk_hashes, versions}` + TTL ngắn + khóa singleflight `SET NX EX` | Tra trước khi chạy `BGE-M3` để các câu hỏi lặp chính xác (hot queries / FAQ / alias đã promote từ L2) đạt **0 lần chạy model AI** (`BGE-M3`, `bge-reranker-base`, NLI, LLM) và **0 truy vấn vector DB**; đồng bộ giữa nhiều worker FastAPI/Uvicorn. **Không lưu vector trên Redis.** |
| **L2 — Semantic Cache** | **PostgreSQL + `pgvector`, bảng cache mới** (`query_cache_entries` với `source_snapshot jsonb`) + **ONNX Local (NLI 2 chiều)** | `{cache_id, standalone_query, embedding vector(1024) BGE-M3, intent, response, citations, source_snapshot, chunk_hashes, versions, ttl}` | Chỉ chạy khi L1 `MISS` và đã qua `Whitelist Intent Gate`. Tận dụng `pgvector` hiện hành để tìm Top-3 câu hỏi tương đồng (`<=>`), qua Guard thực thể/lớp câu hỏi/phủ định rồi kiểm chứng NLI hai chiều. Vector `BGE-M3` tính 1 lần ở bước này được tái sử dụng cho `PgVectorStore.search_dense` khi L2 `MISS`. Khi L2 `HIT`, promote alias `normalized_query_hash` lên L1 Redis. |

*Phạm vi giảm tải thực tế:* Ở quy mô 192 chunks của `medical_knowledge_chunks`, L1 Redis giúp giảm tải chủ yếu cho **CPU/GPU (chạy `BGE-M3`, `bge-reranker-base`, NLI) và chi phí/độ trễ LLM API**, đồng thời giảm truy vấn vector DB ở L2 cho các câu lặp lại chính xác; các thao tác Postgres bắt buộc cho xác thực, phân quyền, `chat_memory`, kiểm tra registry A10 và `audit` (`INV-7`) vẫn thực hiện trên mọi lượt.

### Các phương án đã cân nhắc và loại bỏ

- **Loại bỏ Redis Stack (lưu vector trên Redis):** Dự án đã vận hành PostgreSQL + `pgvector` ([pgvector_store.py](../../backend/app/rag/retriever/pgvector_store.py)); dựng thêm RediSearch làm tăng phức tạp hạ tầng không cần thiết ở giai đoạn hiện tại.
- **Loại bỏ L1 thuần In-Memory RAM (bỏ Redis):** Tuy không cần thêm service, nhưng dữ liệu L1 bị phân mảnh theo từng worker process và không tách bạch được chi phí L1 mạng cục bộ trong bảng ablation.
- **Loại bỏ đặt Cache/Rewrite ở đầu pipeline trước `safety_triage`:** Vi phạm bất biến không gọi LLM trên ca nguy hiểm (`INV-2`) và dễ làm lệch quy trình kiểm toán/chuyển cảnh báo `AlertTicket`.
- **Loại bỏ đặt `Whitelist Intent Gate (BGE-M3)` trước L1 Redis:** Làm mọi câu hỏi hot đã có sẵn trong Redis vẫn phải tốn 1 lượt inference `BGE-M3` trước khi tra L1.

---

## 3. Luồng xử lý mục tiêu

```mermaid
flowchart TB
    IN["User Input"] --> DET["L0–L2 Tất định: load_context -> sanitize_input -> safety_triage -> session_lock_check -> policy_guard"]
    DET -->|"RED / YELLOW / LOCK / BLOCK"| SAFE["Nhánh phản hồi tất định (0 LLM, 0 Cache)"]
    SAFE --> FIN["finalize -> audit -> END"]

    DET -->|"NORMAL + ALLOW"| PF{"Pre-filter tất định (<1ms)<br/>(<= 200 tokens AND không chỉ dấu cá nhân)"}
    PF -->|"Có chỉ dấu cá nhân / > 200 tokens"| RAG["Full RAG: retrieve_evidence -> generate_answer -> output_guard"]
    PF -->|"Đạt"| L1{"L1 Exact Match (Redis)<br/>Hash chuẩn hóa + Version<br/>(Entry đã qua whitelist từ write-back)"}

    L1 -->|"HIT"| RECHECK1["Kiểm tra duyệt nguồn A10, hiệu lực, phien_duyet, hash + OutputPolicyGuard (0 AI model)"]
    RECHECK1 -->|"PASS"| FIN
    RECHECK1 -->|"FAIL / Stale"| RAG

    L1 -->|"MISS"| SF["Singleflight Lock (Redis SET NX EX theo query_hash, fail-open)"]
    SF --> WL{"Embed BGE-M3 (1 lần) + Whitelist Intent Gate<br/>(Margin BGE-M3 trên tập mẫu)"}
    WL -->|"Ngoài whitelist"| RAG_REUSE["Full RAG (Tái sử dụng vector BGE-M3 cho search_dense)"]
    WL -->|"Đạt whitelist"| L2VEC["L2 Vector Search (pgvector Top-3, cùng intent & versions)"]
    L2VEC -->|"Không có ứng viên > ngưỡng"| RAG_REUSE
    L2VEC -->|"Có Top-3"| EGUARD{"Entity / Question-Class / Negation Guard<br/>(Chuẩn hóa không dấu)"}
    EGUARD -->|"Lệch thực thể / lớp / cực tính"| RAG_REUSE
    EGUARD -->|"Khớp"| NLI{"NLI 2 chiều (ONNX Local, batched)<br/>Q_new <-> Q_cache"}
    NLI -->|"MISS"| RAG_REUSE
    NLI -->|"HIT"| RECHECK2["Nạp chunk hiện hành + Kiểm tra duyệt nguồn A10, hiệu lực, phien_duyet, hash + OutputPolicyGuard (0 LLM)"]
    RECHECK2 -->|"PASS"| PROMOTE["Promote alias hash(Q_new) -> L1 Redis"]
    PROMOTE --> FIN
    RECHECK2 -->|"FAIL / Stale"| RAG_REUSE

    RAG --> WB_CHECK{"Đủ điều kiện Write-back?"}
    RAG_REUSE --> WB_CHECK
    WB_CHECK -->|"evidence_ok & sinh/kiểm tra cô lập & whitelist & nguồn vẫn được duyệt"| WB["Async Write-back -> L1 (Redis) + L2 (pgvector)"]
    WB --> FIN
    WB_CHECK -->|"Không đạt"| FIN
```

---

## 4. Các quyết định chi tiết và chốt chặn an toàn

### 4.1. Gia cố recall của `safety_triage` trước khi làm cache

- **Vấn đề:** [SymptomScreenerEngine](../../backend/app/clinical_agents/screener/symptom_screener.py) hiện chỉ dựa trên từ khóa và regex (`CONSCIOUSNESS_FLAGS`, `HYPOXIA_FLAGS`, `SEVERE_DYSPNEA_FLAGS`, `YELLOW_FLAGS`, `RELIEVER_FAIL_PATTERNS`). Nếu bỏ sót các biến thể đời thường/lệch chính tả (vd *"thở hổng nổi"*, *"hụt hơi khi nói"*, *"xịt hoài chả ăn thua"*), ca bệnh sẽ bị xếp `NORMAL` và lọt xuống RAG/cache.
- **Quyết định:**
  - Đo recall của `safety_triage` trên bộ kịch bản đời thường/sai chính tả trước khi triển khai cache.
  - Bổ sung kênh thứ hai dùng vector `BGE-M3` so cosine với tập mẫu dấu hiệu đỏ/vàng theo nguyên tắc **chỉ được nâng mức (monotonic `escalate_risk`), tuyệt đối không hạ mức của regex**.
  - Phải đo song song **False-Positive Rate (FPR)** trên câu hỏi kiến thức chứa từ khóa triệu chứng (ưu tiên nâng lên `YELLOW` / hỏi làm rõ thay vì bắn nhầm cảnh báo khẩn `P0_CRITICAL`).

### 4.2. Whitelist Intent Gate (thay thế Blacklist) và thứ tự tra L1 trước `BGE-M3`

- **Nguyên tắc AND bắt buộc:** Một câu trả lời chỉ được lưu cache và phục vụ từ L1/L2 khi thỏa mãn đồng thời:
  1. Thuộc danh mục **whitelist intent** kiến thức chung (vd: kỹ thuật dùng bình xịt, cách vệ sinh spacer, khái niệm bệnh hen, yếu tố khởi phát chung, cơ chế nhóm thuốc ở mức tổng quát).
  2. Không vượt quá `200` tokens và không chứa chỉ dấu cá nhân / ngữ cảnh thời gian thực.
- **Tối ưu thứ tự chạy (L1 Redis trước `BGE-M3`):**
  - Chỉ chạy **Pre-filter tất định (< 1ms)** (`<= 200 tokens` AND không chứa chỉ dấu cá nhân) trước khi tra **L1 Redis**.
  - Vì mọi entry từng ghi vào L1 (từ write-back hoặc promote từ L2) **đều đã được kiểm chứng thuộc whitelist**, nên khi **L1 HIT** (với chuỗi chuẩn hóa khớp chính xác + còn hợp lệ theo registry A10 & `OutputPolicyGuard`) thì **không cần chạy lại `BGE-M3`**.
  - Chỉ khi **L1 MISS** mới chạy `BGE-M3` một lần để đánh giá **Margin Whitelist Gate**, đồng thời tái sử dụng chính vector đó cho L2 `pgvector` và `search_dense` nếu L2 `MISS`.
- **Kỹ thuật phân loại (khi L1 MISS):** Dùng **biên độ (margin)** giữa điểm cosine cao nhất tới các câu mẫu whitelist và điểm cao nhất tới các câu mẫu âm tính gần nghĩa (*"thuốc của em còn mấy nhát"*, *"em dùng bình xịt sai hay đúng"*) trên `BGE-M3`, thay vì chỉ dùng một ngưỡng cosine đơn lẻ.
- **Đánh đổi có chủ đích:** Nếu dùng bộ lọc đại từ chặt (`"tôi"`, `"em"`), hit rate sẽ giảm ở các câu kiến thức mở đầu bằng đại từ (*"tôi muốn hỏi cách dùng bình xịt"*); hoặc siết theo cụm sở hữu/tình trạng/thời gian (*"của em"*, *"em bị"*, *"tối qua"*, *"hôm nay"*). Mọi lựa chọn đều phải đo và báo cáo cả hit rate lẫn tỷ lệ lọt bẫy.

### 4.3. Query Rewriting (Cắt giảm khỏi v1)

- **Quyết định:** **Không đưa Query Rewriting bằng LLM nhẹ vào v1** để tránh rủi ro kéo thông tin cá nhân/thuốc/liều từ lịch sử hội thoại (`PIIRedactor` trong [pii_redactor.py](../../backend/app/guardrails/pii_redactor.py) không che tên thuốc, liều lượng, triệu chứng) và tránh cộng thêm độ trễ LLM vào chuỗi tuần tự.
- **Điều kiện nếu mở lại ở v2:** Chỉ chạy sau `PIIRedactor`, không truyền `profile`/`care_plan`, chỉ thay đại từ bằng chủ thể kiến thức chung ở lượt trước, và **bắt buộc chạy lại Whitelist Intent Gate** trên câu standalone trước khi tra L1/L2.

### 4.4. Entity, Question-Class & Negation Guard trước NLI + NLI 2 chiều

Trước khi chạy mô hình NLI trên Top-3 ứng viên từ `pgvector`, phải vượt qua bộ guard tất định (sau khi chuẩn hóa không dấu bằng `strip_accents`):

1. **Tập thực thể thuốc, số và đơn vị phải bằng nhau** giữa `Q_new` và `Q_cache` (tái sử dụng `_med_patterns` và `_dose_regex` trong [output_guard.py](../../backend/app/guardrails/output_guard.py)).
   - *Lưu ý thiết kế:* Không dùng nguyên `_EQUIVALENT_MED_GROUPS` của `output_guard.py` (do đang gộp chung `symbicort`, `budesonide`, `formoterol`, `pulmicort`), vì câu hỏi về kỹ thuật hít hoặc chỉ định từng bình xịt là khác nhau. Chỉ chuẩn hóa biệt dược ↔ hoạt chất đơn trùng 1-1 (vd `ventolin ↔ salbutamol`), khác loại/khác phối hợp phải `MISS`.
2. **Cùng lớp câu hỏi:** phân nhóm (*"thế nào / ra sao"*, *"có nên / có được"*, *"có cần"*, *"bao nhiêu / mấy"*, *"khi nào"*). Khác lớp phải `MISS`.
3. **Cùng cực tính phủ định:** có hay không các từ phủ định (*"không"*, *"đừng"*, *"tránh"*, *"chưa"*). Khác cực tính phải `MISS`.
4. **NLI hai chiều (ONNX Local):** Giới hạn **Top-K = 3**, kiểm tra cả hai chiều `(Q_new → Q_cache)` và `(Q_cache → Q_new)` trong một batch. Ngưỡng `entailment` và `contradiction` phải được tinh chỉnh và báo cáo trên bộ cặp đối kháng tự tạo, không mặc định cứng `0.90 / 0.05`.

### 4.5. Versioning, Chunk-level Invalidation & Re-check `OutputPolicyGuard`

- **Không hash toàn bảng `medical_knowledge_chunks`:** Mỗi cache entry lưu danh sách `[(chunk_id, content_hash)]` kèm `{guard_version, prompt_version, guideline_version, lang}`. Khi hit, kiểm tra tồn tại/hash của từng chunk và liên kết phiên bản tài liệu; **không đủ nếu chỉ kiểm tra hash**. Registry A10 phải xác minh trạng thái DA_DUYET, trong khoảng hiệu lực, chưa thu hồi và phien_duyet khớp với nguồn lưu trong cache. Nội dung không đổi nhưng bị thu hồi vẫn phải MISS.
- **Re-check `OutputPolicyGuard` khi Hit (0 LLM, độ trễ phải đo):** Nạp lại `retrieved_chunks` hiện hành theo `chunk_ids` của entry và chạy lại [OutputPolicyGuard.evaluate](../../backend/app/guardrails/output_guard.py#L228) (bao gồm `OUT-LEAK`, `OUT-FALSE-REASSURE`, `OUT-STOP-MED`, `OUT-DIAG`, `OUT-DOSE-LEAK`, `OUT-MED-ALLOW`, [is_extractively_grounded](../../backend/app/guardrails/claim_grounding.py#L33), `OUT-CITE`, `OUT-DISCLAIMER`). Nếu trả về `FAIL`, hủy hit và rơi xuống RAG.
- **Cô lập lúc Write-back:** Đáp án phải được sinh bằng ngữ cảnh kiến thức chung cô lập, không chứa profile/care_plan/history riêng; một đáp án sinh từ ngữ cảnh cá nhân không trở thành hợp lệ chỉ vì thử guard lại với profile=None. Chỉ cho phép ghi cache khi `evidence_ok == True`, `degraded == False`, intent thuộc whitelist, và bản nháp câu trả lời vượt qua `OutputPolicyGuard.evaluate` trong trạng thái **cô lập (`profile=None, history=[]`)** để đảm bảo câu trả lời không phụ thuộc thuốc hay dữ liệu riêng trong hồ sơ của bệnh nhân tạo cache.
- **Promote từ L2 lên L1 (`Alias Promotion`):** Khi một diễn đạt mới `Q_new` HIT ở L2 (đã qua Entity/Class/Negation Guard + NLI 2 chiều + xác minh registry A10 + `OutputPolicyGuard`), ghi thêm alias `normalized_query_hash(Q_new)` lên **L1 Redis** (trỏ cùng `cache_entry_id`, `chunk_hashes`, bộ version và TTL còn lại) để các lượt lặp lại sau của đúng diễn đạt đó hit thẳng L1 (~0 AI inference và 0 truy vấn vector DB), đồng thời vẫn chịu kiểm tra đồng bộ registry A10 và W08 invalidation như L1 thường.
- **Chống nhiễm cache (Cache Poisoning):** Đặt TTL ngắn ở v1 (vd 24 giờ–7 ngày) và cung cấp lệnh/endpoint xóa cache thủ công theo `intent`, theo `chunk_id`, hoặc xóa toàn bộ.

### 4.6. Duyệt nguồn, invalidation và tranh chấp

- `knowledge_documents` có `phien_duyet` và trạng thái `DA_DUYET`/`THU_HOI`/`HET_HIEU_LUC`; thay đổi duyệt/thu hồi/hiệu lực tăng phiên trong giao dịch, đồng thời API cập nhật dấu thời gian `vo_hieu_luc` (`timestamptz`) trực tiếp trên `query_cache_entries` (theo `source_snapshot jsonb`) và xóa khóa L1 liên quan đồng bộ. `source_snapshot jsonb` giữ danh sách `{chunk_id, ma_tai_lieu, phien_duyet, content_hash}` lúc ghi, không FK tới hồ sơ bệnh nhân.
- W08 đóng vai trò dọn định kỳ các entry L2 đã hết hạn/vô hiệu và dọn bổ sung L1 (bao gồm các alias đã promote từ L2) nếu bước xóa đồng bộ gặp lỗi mạng. Đến hạn hiệu lực cũng làm entry không hợp lệ dù chưa có thao tác sửa bản ghi. TTL và xử lý dọn nền chỉ giúp tối ưu dung lượng, không phải hàng rào duy nhất.
- Mỗi hit và trước trả lời/write-back phải kiểm tra registry hiện hành; không dùng bản sao trạng thái duyệt bên trong Redis làm bằng chứng. Không đọc được registry thì không phục vụ hit, cũng không dùng nguồn chưa xác minh cho RAG.
- Điểm kiểm tra nguồn cuối cùng là điểm quyết định phục vụ: thu hồi đã commit trước đó chặn kết quả; thu hồi xảy ra sau khi quyết định/phát hành không giả vờ thu hồi câu trả lời đã gửi. Lưu phiên nguồn và thời điểm kiểm tra trong audit để truy vết.
- Write-back bất đồng bộ phải kiểm tra lại phiên nguồn tại lúc ghi và không ghi dữ liệu stale trở lại sau invalidation. Nếu không bảo đảm kiểm tra và ghi nguyên tử do cache ở kho khác, entry vẫn phải qua kiểm tra đồng bộ khi đọc; stale write không được trở thành stale serve.
- Key/metadata còn chứa phiên bản guard, prompt, whitelist, embedding, NLI và ngôn ngữ. Thay một phiên bản làm entry cũ không phù hợp; không gộp các model embedding khác nhau chỉ vì cùng số chiều.
- Mọi cache hit vẫn đi finalize, lưu tin nhắn/citation và audit theo quyền lượt hiện tại. Không tái sử dụng danh tính/trace của người tạo cache.

### 4.7. Fail-open, chống Thundering Herd & Tương thích CI / Safety Gate

- **Chống Thundering Herd (Cache Stampede):** Khi nhiều request đồng thời hỏi cùng một hot key vừa hết TTL hoặc vừa bị W08 invalidate, dùng khóa **singleflight** ngắn hạn trên Redis (`SET NX EX` theo `normalized_query_hash`, timeout vài giây) để tránh hàng loạt request đồng thời dồn xuống chạy L2/RAG/LLM cho cùng một câu hỏi; nếu Redis lỗi thì bỏ qua khóa (fail-open).
- Kết nối Redis đặt `socket_connect_timeout` và `socket_timeout` ngắn (`50–100ms`). Mọi lỗi kết nối/timeout trên L1 hoặc L2 đều **fail-open đối với tối ưu cache**: ghi log cảnh báo, coi như `CACHE MISS` và đi RAG với đầy đủ kiểm tra quyền, nguồn và guard. Không fail-open đối với quyền truy cập, trạng thái duyệt hoặc kiểm chứng bằng chứng.
- Cung cấp cờ cấu hình `CACHE_ENABLED` (mặc định tắt hoặc dùng `fakeredis` trong unit/property test) để không làm hỏng bộ kiểm thử tại [safety-gate.yml](../../.github/workflows/safety-gate.yml).

---

## 5. Kiểm thử bất biến, Telemetry & Kế hoạch Ablation

### Kiểm thử bất biến an toàn bắt buộc

1. **Property test chặn rò rỉ cache:** Gắn cờ/spy theo dõi (`cache_touched`) vào tầng cache; mọi request có verdict `RED_ZONE`, `YELLOW_ZONE`, `session_locked_red`, `BLOCK`, hoặc ngoài whitelist (kể cả khi đặt L1 trước `BGE-M3` trên các ca dính Pre-filter) mà chạm vào L1/L2 đều làm test fail.
2. **Assertion lúc Write-back:** Từ chối và làm fail test nếu payload write-back (hoặc alias promote L2 → L1) chứa `patient_id`, `profile`, `care_plan`, hoặc intent không thuộc whitelist.
3. **Test thu hồi nguồn:** Nội dung/hash chunk giữ nguyên nhưng tài liệu bị thu hồi/đổi hiệu lực/phien_duyet thì L1/L2 phải MISS, kể cả khi L1 chưa kịp xóa hoặc W08 chưa dọn. Kiểm tra thêm hết hạn theo thời gian, registry lỗi, stale write-back sau invalidate, đổi guard/prompt/whitelist/model và race thu hồi ngay trước quyết định phục vụ.
4. **Test phụ thuộc state của `OutputPolicyGuard`:** Xác nhận các quy tắc như `OUT-FALSE-REASSURE`, `OUT-STOP-MED`, `OUT-DIAG`, `OUT-DOSE-LEAK`, `OUT-MED-ALLOW`, `OUT-GROUNDING` không bị bỏ qua trên đường cache hit.

### Telemetry & Audit Log

Bản xây lại gửi telemetry chi tiết dưới đây tới Langfuse qua adapter bất đồng bộ; code `OrchestrationMetricsCollector`/`finalize_audit.py` hiện tại chỉ là tham khảo. Không tạo bảng trace AI trong DB ứng dụng. DB vẫn lưu tin/citation, ai_trace_id tùy chọn và audit nghiệp vụ tối thiểu gồm bằng chứng nguồn/phiên duyệt đã dùng. Lọc định danh trước xuất; Langfuse lỗi không chặn nghiệp vụ. Mỗi lượt ghi:

- `cache_status`: `BYPASS | L1_HIT | L2_HIT | MISS`
- `cache_entry_id`, `l1_promoted` (`bool`), `whitelist_intent` (`PRE_VALIDATED_L1` khi `L1_HIT`), `whitelist_margin`
- `bi_encoder_sim` (`null` khi `L1_HIT`), `entity_guard_passed`, `nli_fwd_score`, `nli_bwd_score`
- Bộ version đối chiếu (`guard_version`, `prompt_version`, `guideline_version`, `chunk_hashes`, `phien_duyet`)
- Độ trễ từng bước trong `state["latency_ms"]` để tính `p50` / `p95`.

### Bảng Ablation bắt buộc khi đánh giá

Đo trên cùng cấu hình phần cứng (ghi rõ `CPU/GPU`, `batch_size`, số lần `warm-up`), tách riêng tập **câu lặp/hot queries** (đo hiệu quả `L1` + `Alias Promotion`) và tập **paraphrase/đối kháng** (đo `L2` + `NLI` + `Entity Guard`):

| Cấu hình | Hit Rate (Paraphrase hợp lệ) | False-Hit Rate (Cặp đối kháng) | Latency `p50` / `p95` (Tổng) | Chi phí tăng thêm khi `MISS` |
|---|---|---|---|---|
| 1. Baseline (No Cache) | — | — | Đo thực tế | 0 ms |
| 2. L1 Only (Redis Exact Match) | Đo thực tế | Đo thực tế | Đo thực tế | Đo thực tế |
| 3. L1 + L2 Bi-Encoder (`BGE-M3`) | Đo thực tế | Đo thực tế | Đo thực tế | Đo thực tế |
| 4. L1 + L2 Bi-Encoder + NLI 2 chiều (`Top-K=3`) | Đo thực tế | Đo thực tế | Đo thực tế | Đo thực tế |
| 5. L1 + L2 + Entity/Class/Negation Guard + NLI 2 chiều | Đo thực tế | Đo thực tế | Đo thực tế | Đo thực tế |

*(Lưu ý khi phân tích độ trễ: ở cấu hình mới, `L1_HIT` không tốn thời gian embed `BGE-M3`; còn khi `L1_MISS` và đi xuống `L2`, vector `BGE-M3` được tái sử dụng trực tiếp cho `search_dense`, nên thời gian embed `BGE-M3` không bị tính lặp so với Baseline RAG — chi phí cộng thêm thực tế trên ca `MISS` chỉ là kiểm tra `Whitelist Margin` + truy vấn `pgvector` Top-3 + Guard thực thể + NLI 2 chiều.)*

---

## 6. Thứ tự thực hiện đề xuất

1. **Bước 1 — Dữ liệu & Baseline Triage:** Chạy mốc baseline hiện tại với [safety_benchmark.py](../../scripts/safety_benchmark.py) và bộ `pytest` safety gate; xây bộ dữ liệu mới (ca triage đời thường/teencode, ~100 câu whitelist, ~100 câu bẫy `NORMAL` cá nhân, tập paraphrase hợp lệ và cặp đối kháng NLI); đo recall hiện tại của `safety_triage` (và đánh giá kênh semantic nâng mức nếu cần).
2. **Bước 2 — Whitelist Intent Gate:** Cài đặt gate dựa trên margin `BGE-M3` + bộ lọc chỉ dấu cá nhân + bộ test riêng.
3. **Bước 3 — L1 Redis & L2 Bi-Encoder (`pgvector`):** Thêm Redis L1 fail-open + bảng L2 `pgvector` với `chunk_hashes`, phiên duyệt/hiệu lực nguồn, versioning, W08 invalidation và kiểm tra `OutputPolicyGuard` cô lập.
4. **Bước 4 — Guard thực thể/lớp/phủ định & NLI 2 chiều (ONNX):** Cài đặt guard tất định, chạy NLI 2 chiều `Top-K=3`, tinh chỉnh ngưỡng trên tập cặp đối kháng.
5. **Bước 5 — Bất biến & Telemetry:** Viết property tests (`cache_touched == False` cho ca nguy hiểm/bị chặn), assert lúc write-back, và gửi trace Langfuse cho từng cache hit và giữ audit nghiệp vụ tối thiểu trong DB.
6. **Bước 6 — Ablation & Báo cáo:** Đo `p50`/`p95`, Hit Rate, False-Hit Rate, overhead khi `MISS` trên phần cứng cố định, và chạy lại toàn bộ `safety-gate` theo [SAFETY_RELEASE_FREEZE.md](../../docs/SAFETY_RELEASE_FREEZE.md).
