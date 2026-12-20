# C3 — Component

[Danh mục C4](README.md) · [C2](C2-CONTAINER.md)

**Phạm vi:** phóng to API và WORKER. Component là module Python; mũi tên là lời gọi interface, không phải HTTP. Tên là đề xuất cho bản xây lại.

## 1. API — component nghiệp vụ

```mermaid
flowchart TB
    WEB["WEB"]
    DB[("DB")]
    subgraph API["Container: API — FastAPI"]
        HTTP["A01 — HTTP Controllers<br/>Validate, định tuyến, khóa chống trùng"]
        AUTH["A02 — Identity and Access<br/>JWT, vai trò, quyền bổ sung, quyền theo đợt"]
        PLAN["A03 — Episode and Plan<br/>Đợt, kế hoạch JSONB có phiên bản"]
        OBS["A04 — Observation and Medication<br/>observations, medication_logs"]
        RULE["A06 — Screening<br/>Rules YAML có version, screening_results"]
        CASE["A07 — Case Management<br/>care_cases, nhận việc, quyết định bác sĩ"]
        CHAT["A09 — Conversation and AI<br/>Điều phối pipeline AI"]
        SOURCE["A10 — Knowledge Registry<br/>Tài liệu, duyệt, vô hiệu cache"]
        STORE["A11 — Persistence<br/>Repository, Unit of Work, care_events"]
    end
    WEB -->|"HTTPS JSON"| HTTP
    HTTP --> AUTH
    HTTP -->|"Tạo đợt, duyệt, gia hạn, kết thúc"| PLAN
    HTTP -->|"Gửi phiếu, tick thuốc, báo triệu chứng"| OBS
    HTTP -->|"Nhận việc, ghi xử lý, quyết định"| CASE
    HTTP -->|"Tin nhắn, tóm tắt"| CHAT
    HTTP -->|"Quản lý/duyệt tài liệu"| SOURCE
    OBS -->|"Sàng lọc ngay sau lưu"| RULE
    RULE -->|"Mở hồ sơ theo khoa_chuyen_ho_tro"| CASE
    CHAT -->|"Triệu chứng đã trích xuất"| OBS
    CHAT -->|"Kế hoạch đang duyệt"| PLAN
    CHAT -->|"Dữ liệu cho tóm tắt"| CASE
    CASE -->|"Bác sĩ đổi điều trị: kế hoạch mới"| PLAN
    PLAN -->|"Rà hồ sơ mở khi kết thúc đợt"| CASE
    AUTH --> STORE
    PLAN --> STORE
    OBS --> STORE
    RULE --> STORE
    CASE --> STORE
    CHAT --> STORE
    SOURCE --> STORE
    STORE -->|"SQL"| DB
```

| ID | Trách nhiệm và bảng sở hữu | Use case |
|---|---|---|
| A01 | Validate Pydantic, ánh xạ lỗi, khóa chống trùng; endpoint check-in điều phối A04 trong một Unit of Work | Mọi API |
| A02 | `users`, `patients`; vai trò + `quyen_bo_sung` (`tiep_nhan`, `duyet_nguon`); quyền theo bệnh nhân và đợt; ghi `TU_CHOI_QUYEN` | Xuyên suốt |
| A03 | `care_episodes`, `care_plans`; schema `noi_dung`; tính lịch nhắc từ kế hoạch (dùng chung cho W01/W02) | UC-CP-01, UC-EP-01 |
| A04 | `observations`, `medication_logs`; schema `du_lieu`, tách `chua_do`/`0` | UC-CI-01, UC-RM-01, UC-SY-01 |
| A06 | `screening_results`; nạp rules YAML theo version; tất định, không dùng LLM quyết định | UC-CI-01, UC-SY-01 |
| A07 | `care_cases`; nhận việc nguyên tử, trả việc, chuyển bác sĩ, đóng | UC-AL-01, UC-DR-01, UC-NR-01 |
| A09 | `chat_conversations`, `chat_messages`, `ai_summaries`; điều phối A12–A16 | UC-QA-01, UC-SY-01 (chat) |
| A10 | `knowledge_documents`, `knowledge_chunk_links`; duyệt/thu hồi → tăng `phien_duyet` → gọi A16 vô hiệu | UC-QA-01 |
| A11 | Repository, Unit of Work, ghi `care_events` | Xuyên suốt |

Module ghi bảng của mình; cần dữ liệu module khác thì gọi interface có kiểm tra quyền. Mã A05, A08 bỏ trống (A05 gộp vào A04; A08 ca trực thuộc Hướng phát triển).

## 2. API — pipeline AI (trọng tâm đồ án)

```mermaid
flowchart LR
    L1[("CACHE-L1")]
    DB[("DB / L2")]
    VEC[("VECTOR")]
    AI["External: Mô hình AI"]
    TRACE["External: Langfuse"]
    subgraph API["Container: API — góc nhìn AI"]
        CHAT["A09 — Orchestrator"]
        INPUT["A12 — Input Guard and Intent<br/>Intent + kiểm tra chính sách (input_policies.yaml);<br/>phát hiện khẩn, phủ định/giả định; trích xuất triệu chứng"]
        OBS["A04 — Observation"]
        CACHE["A16 — Query Cache<br/>L1 exact, L2 semantic (cosine ≥ 0.82) + guard thực thể"]
        PCACHE["A17 — Agentic Plan Cache (hướng phát triển)<br/>Mẫu kế hoạch theo intent + từ khóa nhiệm vụ"]
        TOOLS["Tool Registry<br/>Allowlist tool + schema tham số, kiểm tra quyền A02"]
        RET["A13 — Retrieval<br/>Hybrid search, rerank, lọc tài liệu đã duyệt"]
        REG["A10 — Knowledge Registry"]
        PLAN["A03 — Plan"]
        GATE["A14 — Model Gateway<br/>Giảm định danh, timeout, giới hạn token"]
        OUT["A15 — Output Guard<br/>Bám nguồn, phạm vi, citation"]
    end
    CHAT --> INPUT
    INPUT -->|"Phân loại/trích xuất cần LLM"| GATE
    CHAT -->|"bao_trieu_chung: dữ liệu đã trích"| OBS
    CHAT -->|"kien_thuc_chung + whitelist"| CACHE
    CACHE --> L1
    CACHE -->|"Top-K L2"| DB
    CACHE -->|"Kiểm tra phien_duyet"| REG
    CACHE -->|"Re-check hit"| OUT
    CHAT -->|"MISS hoặc câu cá nhân: tra mẫu kế hoạch"| PCACHE
    PCACHE -->|"Tra/ghi agent_plan_templates"| DB
    PCACHE -->|"MISS: planner LLM"| GATE
    CHAT -->|"Thực thi các bước"| TOOLS
    TOOLS -->|"Bước truy xuất"| RET
    RET -->|"Kế hoạch đang duyệt"| PLAN
    RET --> VEC
    RET -->|"Lọc đoạn DA_DUYET"| REG
    CHAT -->|"Sinh câu trả lời"| GATE
    GATE --> AI
    CHAT --> OUT
    CHAT -->|"Write-back kiến thức chung"| CACHE
    CHAT -->|"Write-back mẫu kế hoạch đã trừu tượng hóa"| PCACHE
    CHAT -.->|"Trace bất đồng bộ"| TRACE
```

- **A12** chạy đầu tiên và trả về **hai kết quả độc lập**: `intent` (một trong 5 loại) và `policy_hits` (danh sách vi phạm chính sách). Chính sách không phải intent: "tôi muốn bỏ thuốc xịt vì thấy khỏe rồi" có intent `ca_nhan_ke_hoach` nhưng vi phạm `POL-MED-STOP`. Bảy chính sách kế thừa từ hệ thống cũ, nằm trong `input_policies.yaml` có version, kiểm tra **trước** cache và planner:

  | Chính sách | Hành động | Mở hồ sơ |
  |---|---|---|
  | `POL-SELFHARM` tự gây hại, khủng hoảng tâm lý | Thông điệp hỗ trợ an toàn đã duyệt + số đường dây nóng; không gọi LLM | Có, `ho_tro_cham_soc`, ưu tiên `KHAN` |
  | `POL-INJECT` prompt injection, jailbreak | Từ chối | Không |
  | `POL-MED-STOP` tự ý ngừng/bỏ thuốc kiểm soát (thuốc xịt và thuốc uống: Prednisolone, Methylprednisolone, Montelukast, Theophylline) | Từ chối + khuyên trao đổi với bác sĩ | Có, `ho_tro_cham_soc`, ưu tiên `CAO` |
  | `POL-MED-DOSE` tự tăng/giảm liều | Từ chối + hướng về kế hoạch hành động đã duyệt | Không |
  | `POL-RX-NEW` xin kê đơn, kháng sinh, thuốc ngoài đơn | Từ chối | Không |
  | `POL-DIAG` yêu cầu chẩn đoán bệnh mới | Từ chối, gợi ý đi khám | Không |
  | `POL-OOS` ngoài phạm vi hô hấp/hen | Từ chối lịch sự (trùng intent `ngoai_pham_vi`) | Không |

  Có vi phạm `BLOCK` thì `trang_thai_an_toan = BI_CHAN`, ghi `guard_result.policy_hits`, bỏ qua cache/plan cache/LLM. Riêng dấu hiệu khẩn (`khan_cap`) vẫn được ưu tiên cao nhất: nếu một tin vừa khẩn vừa vi phạm chính sách, hiển thị hướng dẫn khẩn trước.
- Phần còn lại của **A12**: Intent `khan_cap` trả thông điệp đã duyệt ngay, không gọi LLM sinh. Câu hỏi "khi nào cần cấp cứu" hay câu phủ định không bị coi là đang báo triệu chứng. Với `bao_trieu_chung`, A12 trích xuất các trường hen vào `du_lieu` (đánh dấu `ai_trich_xuat`), hỏi lại nếu thiếu; A06 mới là bên quyết định mức độ.
- **A16** chỉ nhận `kien_thuc_chung` thuộc whitelist. Hit phải qua kiểm tra `phien_duyet` (A10) và Output Guard (A15); không xác minh được thì coi là MISS. Lỗi cache fallback RAG. Embedding câu hỏi tái sử dụng cho A13 khi MISS.
- **A17 — hướng phát triển, chưa dùng ở v1** (v1 chọn tool theo luật cố định, xem 04-BACKEND-STRUCTURE). ([ADR-002](../decisions/ADR-002-AGENTIC-PLAN-CACHING.md)) cache *cách làm*, không cache *câu trả lời*: khóa theo intent + `task_keywords` + versions. HIT thì điền placeholder từ ngữ cảnh phiên và slot (quy tắc, hoặc model nhỏ qua A14), bỏ bước planner LLM. Áp dụng cho `kien_thuc_chung` và `ca_nhan_ke_hoach`; không cho `khan_cap`, `bao_trieu_chung`. Write-back chỉ khi Output Guard đạt và validator xác nhận template không chứa dữ liệu bệnh nhân.
- **Tool Registry** là allowlist các tool A09 được gọi (`get_active_plan`, `get_medication_logs`, `search_knowledge`, ...), mỗi tool có schema tham số và tự kiểm tra quyền qua A02. Template chỉ quyết định gọi tool nào, không cấp thêm quyền.
- **A13** kết hợp đoạn tài liệu đã duyệt và kế hoạch cá nhân (bằng chứng loại `ke_hoach`). Thiếu hoặc mâu thuẫn nguồn thì hỏi thêm hoặc gợi ý liên hệ điều dưỡng.
- **A14** là điểm duy nhất gọi nhà cung cấp AI; tập trung model, timeout, giới hạn đầu vào.
- **A15** áp dụng cho cả câu trả lời mới và cache hit; không đạt thì thay bằng phản hồi dự phòng.
- **A09** lưu `chat_messages` với `citations` (snapshot), `intent`, `cache_layer`, `plan_cache`, `guard_result`, `do_tre_ms`, `ai_trace_id`. Đây là nguồn số liệu đánh giá AI.

Lớp và trình tự gọi chi tiết ở [C4 Code](C4-CODE.md). Chi tiết cache theo [ADR-001](../decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md) và [ADR-002](../decisions/ADR-002-AGENTIC-PLAN-CACHING.md).

## 3. Worker

```mermaid
flowchart TB
    DB[("DB")]
    subgraph WORK["Container: WORKER — Python"]
        CRON["Cron scheduler"]
        W01["W01 — Reminder<br/>Mỗi phút: lần nhắc đến hạn → notifications"]
        W02["W02 — Non-response Monitor<br/>Mỗi giờ: thiếu check-in liên tiếp → care_cases"]
        W03["W03 — Screening Backfill<br/>Mỗi phút: observations chưa có screening_results"]
        W04["W04 — Cache Cleanup<br/>Hằng ngày: xóa L2 và mẫu kế hoạch hết hạn/vô hiệu"]
        LIB["Thư viện module A03, A04, A06, A07, A11"]
    end
    CRON --> W01
    CRON --> W02
    CRON --> W03
    CRON --> W04
    W01 --> LIB
    W02 --> LIB
    W03 --> LIB
    W04 --> LIB
    LIB -->|"SQL"| DB
```

Mọi ghi của worker dùng khóa chống trùng (`notifications.khoa_chong_trung`, `care_cases.khoa_chuyen_ho_tro`, `screening_results (ma_observation, lan_danh_gia)`) với `ON CONFLICT DO NOTHING`, nên chạy lại hoặc chạy chồng không tạo trùng. Không cần lease. Worker không đọc hồ sơ ngoài phạm vi tác vụ và ghi `care_events` với `loai_tac_nhan = he_thong`. L1 Redis tự hết hạn theo TTL nên W04 chỉ dọn L2 và `agent_plan_templates`.

## 4. Bất biến cần giữ khi triển khai

| Tình huống | Component | Bất biến |
|---|---|---|
| Đổi kế hoạch | A03 | Bản cũ giữ nguyên; log cũ trỏ bản cũ; `med_key` ổn định |
| Tick bù | A04 | Gắn đúng `(med_key, ngày, giờ)` dự kiến; một lần một ghi nhận |
| Form và chat cùng báo triệu chứng | A12, A04, A06 | Cùng schema `du_lieu`, cùng rules; giữ tin nhắn gốc |
| Hai người nhận cùng việc | A07 | Chỉ một `UPDATE` thành công |
| Sàng lọc lỗi | A06, W03 | Quan sát đã lưu không mất; chạy bù không tạo hồ sơ trùng |
| AI hoặc vector lỗi | A09, A13–A15 | Phản hồi dự phòng; form vẫn hoạt động |
| Thu hồi tài liệu | A10, A16 | Không phục vụ cache có `phien_duyet` cũ |
| Plan cache | A17, Tool Registry | Template không chứa dữ liệu bệnh nhân; chỉ gọi tool trong allowlist; quyền kiểm tra khi thực thi |
