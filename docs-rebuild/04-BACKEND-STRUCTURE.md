# Cấu trúc mã nguồn backend — bản xây lại

Ngày 03/12/2026. Trạng thái: **đã dựng khung** trong `backend/src/` (04/12/2026); `backend/app/` cũ giữ nguyên đến khi thay thế xong. Đi kèm [C3 Component](C4Architecture/C3-COMPONENT.md), [C4 Code](C4Architecture/C4-CODE.md) và [DB 18 bảng](DATABASE_DESIGN.md).

## 1. Nguyên tắc

1. **Module trước, layer sau:** `src/modules/<module>/`, layer nằm bên trong module.
2. **17 component C3 gom thành 9 module.** Không tạo một module cho mỗi component.
3. **Module nghiệp vụ dùng file phẳng**: mỗi file là một layer. Một file vượt khoảng 300 dòng thì mới tách thành thư mục cùng tên.
4. **Chỉ `assistant/` chia thư mục con**, vì đây là pipeline AI phức tạp và là trọng tâm đồ án.
5. **Module chỉ ghi bảng của mình**, đúng ranh giới sở hữu ở C3.

## 2. Cây thư mục

```
backend/
├── pyproject.toml
├── .importlinter                 # kiểm tra quy tắc phụ thuộc (mục 5)
├── src/
│   ├── main.py                   # tạo FastAPI app, gắn router các module
│   ├── core/                     # hạ tầng dùng chung, không chứa nghiệp vụ
│   │   ├── config.py             # Settings (pydantic-settings), feature flags cache
│   │   ├── db.py                 # engine, session, UnitOfWork
│   │   ├── security.py           # JWT, AuthContext, dependency get_ctx
│   │   ├── events.py             # ghi care_events (A11)
│   │   ├── redis.py              # client Redis dùng chung
│   │   └── errors.py             # lỗi miền → HTTP
│   ├── modules/
│   │   ├── identity/
│   │   ├── care/
│   │   ├── observation/
│   │   ├── screening/
│   │   │   └── rules/asthma_v1.yaml   # bản đề xuất ở docs-rebuild/screening/
│   │   ├── cases/
│   │   ├── notifications/
│   │   ├── knowledge/
│   │   ├── cache/
│   │   └── assistant/            # xem mục 4
│   └── workers/
│       ├── scheduler.py          # đăng ký cron
│       ├── reminder.py           # W01
│       ├── non_response.py       # W02
│       ├── screening_backfill.py # W03
│       └── cache_cleanup.py      # W04
├── migrations/                   # Alembic
└── tests/
    ├── modules/<module>/         # cùng cây với src/modules
    ├── workers/
    └── eval/                     # đánh giá AI offline (intent, faithfulness, cache)
```

## 3. Module nghiệp vụ (file phẳng)

Ví dụ `observation/`:

```
observation/
├── router.py       # API: endpoint FastAPI; validate, lấy AuthContext, gọi service
├── service.py      # Application: nghiệp vụ, giao dịch. Public API duy nhất của module
├── repository.py   # Infrastructure: truy vấn SQL
├── models.py       # Infrastructure: bảng SQLAlchemy
└── schemas.py      # DTO request/response + schema Pydantic cho cột jsonb
```

Module nào không cần đủ năm file thì bỏ bớt, ví dụ `cache/` không có `router.py`.

### Bảng ánh xạ module → C3 → DB

| Module | Component C3 | Bảng sở hữu | File đặc thù |
|---|---|---|---|
| `identity` | A02 | `users`, `patients` | `policy.py`: kiểm tra quyền theo vai trò, `quyen_bo_sung`, đợt |
| `care` | A03 | `care_episodes`, `care_plans` | `schedule.py`: tính lần nhắc/check-in từ `noi_dung` (dùng chung W01, W02) |
| `observation` | A04 | `observations`, `medication_logs` | `schemas.py` chứa schema `du_lieu` (tách `chua_do` khỏi `0`) |
| `screening` | A06 | `screening_results` | `engine.py` (tất định, không LLM), `rules/*.yaml` |
| `cases` | A07 | `care_cases` | Nhận việc nguyên tử trong `repository.py` |
| `notifications` | (W03 cũ) | `notifications` | — |
| `knowledge` | A10, A13 | `knowledge_documents`, `knowledge_chunk_links`; đọc `medical_knowledge_chunks` | `retriever.py` (hybrid search + rerank) |
| `cache` | A16 | `query_cache_entries` | `l1_redis.py`, `l2_pgvector.py` cùng hiện thực `CacheLayer` |
| `assistant` | A09, A12, A14, A15, A17, Tool Registry | `chat_conversations`, `chat_messages`, `ai_summaries`, `agent_plan_templates` | Xem mục 4 |
| `core` | A01, A11 | `care_events` | — |

A01 (HTTP Controllers) phân tán thành `router.py` của từng module cùng phần xử lý lỗi chung trong `core/errors.py`.

## 4. Module `assistant/` (pipeline AI)

```
assistant/
├── router.py              # POST /chat, GET /conversations, GET /conversations/{ma}/messages
├── orchestrator/          # A09, LangGraph (tách thư mục vì > 300 dòng)
│   ├── state.py           # ChatState + Deps (component tiêm vào)
│   ├── nodes.py           # 8 node theo C4-CODE mục 3
│   ├── edges.py           # hàm định tuyến tất định
│   ├── builder.py         # nối node/cạnh
│   └── orchestrator.py    # ChatOrchestrator.handle()
├── factory.py             # lắp component thật, đọc cờ CACHE_ENABLED / PLAN_CACHE_ENABLED
├── messages.py            # thông điệp cố định đã duyệt (khẩn, từ chối, fallback)
├── summarizer.py          # tạo ai_summaries (chưa làm)
├── repository.py          # chat_*, ai_summaries
├── models.py
├── schemas.py             # ChatTurn, ChatReply, AuthContext dùng lại từ core
├── guards/
│   ├── input_guard.py     # A12: intent, khẩn cấp, phủ định; extract_symptoms
│   ├── policy_checker.py  # A12: 7 chính sách POL-*, trả policy_hits
│   ├── policies/input_policies.yaml   # kế thừa backend/app/guardrails/policies/
│   └── output_guard.py    # A15
├── planning/              # A17 + planner
│   ├── planner.py
│   ├── executor.py
│   ├── plan_cache.py      # match, bind, store_from_trace, record_outcome
│   ├── validator.py       # PlanTemplateValidator
│   └── repository.py      # agent_plan_templates
├── tools/
│   ├── base.py            # Protocol Tool, ToolSpec, ToolResult
│   ├── registry.py        # allowlist
│   ├── get_active_plan.py       # → care.service
│   ├── get_medication_logs.py   # → observation.service
│   └── search_knowledge.py      # → knowledge.service
├── llm/
│   ├── gateway.py         # A14: model, timeout, giảm định danh
│   └── tracer.py          # Langfuse adapter
└── prompts/               # prompt có version, file .md hoặc .jinja
```

Đồ thị chat v1 (8 node):

```
classify_input ─┬─ khẩn / BLOCK / OOS / lỗi → canned_reply ───┐
                ├─ bao_trieu_chung → symptom_intake ───────────┤
                ├─ kien_thuc_chung → query_cache_lookup ─HIT───┤
                │                      └─MISS┐                 │
                └─ ca_nhan_ke_hoach ──────── retrieve           │
                     retrieve → generate_answer → output_guard ┤
                     (lỗi bất kỳ) → canned_reply ──────────────┤
                                  finalize (ghi cache + lưu) → END
```

- `canned_reply`: node duy nhất trả thông điệp đã duyệt, không gọi LLM. `nodes.canned_kind` chọn loại: khẩn cấp (mở hồ sơ KHAN), từ chối chính sách (POL-*), hoặc fallback.
- `retrieve`: chọn tool theo luật cố định (`planning/tool_selection.py`), không gọi LLM: câu về bản thân (intent `ca_nhan_ke_hoach` hoặc có chỉ dấu "của tôi") đọc `get_active_plan` trước; mọi câu gọi `search_knowledge`. Sau đó chạy qua `PlanExecutor` (allowlist + kiểm tra quyền).
- `finalize`: nếu Output Guard đạt (`answer_ok`) thì ghi query cache (chỉ `kien_thuc_chung` dùng toàn tài liệu), rồi dựng `ChatReply` và lưu lượt chat.
- **Hướng phát triển:** planner LLM + Agentic Plan Cache (A17, [ADR-002](decisions/ADR-002-AGENTIC-PLAN-CACHING.md)). Code đã có ở `planning/` (`planner.py`, `plan_cache.py`, `validator.py`, `repository.py`, bảng `agent_plan_templates`) nhưng chưa nối vào đồ thị v1; cột `chat_messages.plan_cache` luôn `BO_QUA`. Khi số tool tăng và việc chọn tool không còn suy ra được từ intent thì thay `retrieve` bằng `plan_cache_match → plan → execute_plan`.

Pattern dùng: Strategy (`CacheLayer` L1/L2), Registry (`ToolRegistry` = allowlist), Dependency Injection (`Deps`), Factory (`factory.build_orchestrator`), Repository/Service (module nghiệp vụ).

Ánh xạ với [C4 Code](C4Architecture/C4-CODE.md): mỗi lớp trong sơ đồ lớp nằm ở đúng một file trên. Riêng `QueryCache` nằm ở module `cache/`, còn `Retriever` và `KnowledgeRegistry` nằm ở `knowledge/`.

## 5. Quy tắc phụ thuộc

```mermaid
flowchart LR
    R["router.py"] --> S["service.py"] --> RE["repository.py"] --> M["models.py"]
    S -.->|"chỉ service của module khác"| S2["other_module.service"]
    W["workers/*"] --> S
    T["assistant/tools/*"] --> S
    ALL["mọi module"] --> C["core/"]
```

1. Luồng gọi trong module đi một chiều: `router → service → repository → models`.
2. Module khác **chỉ import `service.py`** (và `schemas.py` để lấy kiểu dữ liệu). Không import `repository` hay `models` của nhau.
3. `core/` không import `modules/`.
4. `workers/` chỉ gọi `service` của các module, không viết SQL trực tiếp.
5. `assistant/tools/` là cửa duy nhất để pipeline AI chạm dữ liệu nghiệp vụ; mỗi tool truyền `AuthContext` xuống service để kiểm tra quyền.
6. Giao dịch nhiều module (ví dụ phiếu kèm tick thuốc, hoặc sàng lọc mở hồ sơ) dùng chung `UnitOfWork` của `core/db.py`, truyền vào các service.

Kiểm tra bằng `import-linter` trong CI:

```ini
[importlinter]
root_package = src

[importlinter:contract:core-independent]
name = core khong phu thuoc modules
type = forbidden
source_modules = src.core
forbidden_modules = src.modules

[importlinter:contract:module-layers]
name = layer mot chieu trong moi module
type = layers
layers =
    router
    service
    repository
    models
containers =
    src.modules.identity
    src.modules.care
    src.modules.observation
    src.modules.screening
    src.modules.cases
    src.modules.notifications
    src.modules.knowledge
    src.modules.cache
```

Hai hợp đồng trên kiểm tra quy tắc 1 và 3. Quy tắc 2 (không import `repository`/`models` của module khác) nên thêm một hợp đồng `forbidden` cho từng module khi dựng code; trước đó giữ bằng review.

## 6. Chuyển từ backend hiện tại

Backend cũ chia theo layer (`app/api`, `app/models`, `app/repositories`, `app/services`, `app/rag`, `app/guardrails`, `app/orchestration`, `app/clinical_agents`, `app/workers`). Bản xây lại viết mới trong `src/`. Code cũ còn tái dùng được thì chuyển theo bảng dưới:

| Code cũ | Đích dự kiến |
|---|---|
| `app/rag/` | `modules/knowledge/retriever.py` |
| `app/guardrails/` | `modules/assistant/guards/` |
| `app/llm/` | `modules/assistant/llm/` |
| `app/orchestration/` | `modules/assistant/orchestrator.py` + `planning/` |
| `app/clinical_agents/screener/` | Tham khảo cho `modules/screening/engine.py` (bỏ phần dùng LLM quyết định) |
| `app/core`, `app/db` | `src/core/` |

Bảng này chỉ dựa vào tên thư mục. Cần đọc code cũ trước khi quyết định giữ phần nào.
