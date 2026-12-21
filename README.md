# Aftercare-AI

Hệ thống hỗ trợ bệnh nhân **hen phế quản sau xuất viện** thực hiện kế hoạch chăm sóc do bác sĩ xác nhận. Hệ thống kết hợp quản lý kế hoạch, nhắc thuốc, check-in, sàng lọc theo quy tắc và một **AI Agent hỏi đáp có nguồn** (RAG + đọc dữ liệu cá nhân của bệnh nhân).

> **Lưu ý:** AI không chẩn đoán, không kê đơn, không tự thay đổi điều trị; quyết định chuyên môn thuộc bác sĩ. Dự án là đồ án, chạy trên dữ liệu mô phỏng, chưa dùng hồ sơ bệnh nhân thật. Nội dung và quy tắc y tế cần được thẩm định trước khi dùng thực tế.

## Chức năng chính

| Vai trò | Làm được gì |
|---|---|
| **Bệnh nhân** | Xem kế hoạch, check-in bằng form, ghi nhận dùng thuốc (có tick bù), báo triệu chứng bằng form hoặc chat, hỏi chatbot, xem lịch tái khám |
| **Điều dưỡng** (một đội chung) | Nhận độc quyền và xử lý cảnh báo, liên hệ bệnh nhân mất phản hồi, chuyển ca cho bác sĩ |
| **Bác sĩ** (phụ trách theo đợt) | Lập và kích hoạt kế hoạch, đánh giá ca được chuyển, đặt lịch tái khám, kết thúc hoặc gia hạn đợt theo dõi |
| **Quản trị viên** | Quản lý tài khoản, quyền, nguồn tri thức (tải PDF lên để nạp vào kho RAG) |

Chi tiết phạm vi, use case và phân quyền: [docs-rebuild/](docs-rebuild/).

## Kiến trúc hệ thống

```mermaid
flowchart TB
    USER["Bệnh nhân / Điều dưỡng / Bác sĩ / Quản trị viên"]
    subgraph SYS["Aftercare-AI (Docker Compose, một máy)"]
        WEB["web: Nginx + React/Vite<br/>giao diện theo vai trò, form, chat"]
        subgraph BE["backend: FastAPI (1 tiến trình)"]
            API["API theo module<br/>identity, care, observation, screening,<br/>cases, assistant, knowledge, cache, notifications"]
            SCH["Scheduler (APScheduler)<br/>W01 nhắc thuốc · W02 mất phản hồi<br/>W03 sàng lọc bù · W04 dọn cache"]
        end
        DB[("PostgreSQL 16 + pgvector<br/>18 bảng nghiệp vụ, chunk tri thức,<br/>cache L2, plan cache")]
        REDIS[("Redis 7<br/>cache L1, khớp nguyên văn")]
        FILES[("Kho PDF tài liệu nguồn")]
    end
    LLM["OpenRouter (chính) / Gemini (dự phòng)"]
    LF["Langfuse (tuỳ chọn)<br/>trace LLM"]

    USER -->|HTTPS| WEB -->|"REST /api/v1"| API
    API --> DB
    API --> REDIS
    API --> FILES
    API -->|"ngữ cảnh đã che PII"| LLM
    API -.->|trace| LF
    SCH --> DB
```

Chi tiết: [C1–C4](docs-rebuild/C4Architecture/README.md). Worker không gọi LLM; sàng lọc đồng bộ và hướng dẫn khẩn không phụ thuộc worker.

## Kiến trúc AI

### Luồng xử lý một tin nhắn

```mermaid
flowchart TD
    S([Tin nhắn bệnh nhân]) --> IG["Input guard<br/>chặn, cờ đỏ, che PII"]
    IG --> L1{"L1 Redis<br/>khớp nguyên văn"}
    L1 -- "answer" --> ANS["Trả lời đã duyệt<br/>0 LLM"]
    L1 -- "template / plan" --> EX
    L1 -- MISS --> C["classify (gpt-4o-mini)<br/>phân loại ý định"]

    C -- "khẩn / chặn / ngoài phạm vi" --> CR["canned_reply<br/>0 LLM"]
    C -- "báo triệu chứng" --> SI["symptom_intake<br/>trích triệu chứng"]
    C -- "kiến thức / cá nhân / thao tác" --> L2{"L2 pgvector<br/>cosine ≥ 0.82"}

    L2 -- "HIT answer" --> ANS
    L2 -- "HIT template / plan / action" --> EX["Executor<br/>TEMPLATE: tool + điền mẫu (0 LLM)<br/>PLAN: tool + LLM soạn câu<br/>ACTION: thẻ thao tác (0 LLM)"]
    L2 -- "MISS kiến thức" --> RAG["RAG: retrieve + generate<br/>gemini-3.7-flash"]
    L2 -- "MISS cá nhân" --> AG["Agent loop<br/>gọi tool chỉ-đọc ≤ 3 lần"]

    EX --> OG
    RAG --> OG
    AG --> OG["Output guard<br/>đối chiếu câu trả lời với nguồn"]
    OG --> FIN
    ANS --> FIN
    CR --> FIN
    SI --> FIN["finalize: lưu chat"]
    FIN --> R(["Trả lời + citation + thẻ thao tác"])
```

Mọi lỗi (tool, tài liệu, LLM, Output guard không đạt) đều về `canned_reply`. Chi tiết từng đoạn: [docs/SO_DO_AGENT_FAQ_CACHE.md](docs/SO_DO_AGENT_FAQ_CACHE.md).

### Agent loop cho câu hỏi cá nhân

```mermaid
sequenceDiagram
    autonumber
    actor BN as Bệnh nhân
    participant FE as Frontend
    participant AG as Agent (LLM)
    participant TL as Tool chỉ-đọc
    participant OG as Output guard
    BN->>FE: "Tuần này tôi uống thuốc đủ chưa?"
    FE->>AG: câu hỏi + ma_dot lấy từ phiên
    loop tối đa 3 lần gọi tool, 4 lượt LLM, 45 s
        AG->>TL: get_active_plan / get_medication_logs / get_checkin_history / search_knowledge
        TL-->>AG: dữ liệu + câu nguồn (số liệu do code tính)
    end
    AG->>OG: câu trả lời chép từ câu nguồn
    OG-->>FE: câu trả lời đạt (hoặc canned_reply)
    FE-->>BN: câu trả lời + thẻ thao tác
    BN->>FE: bấm thẻ "Ghi nhận đã uống thuốc"
    FE->>FE: gọi REST API kèm idempotency key (agent không tự ghi)
```

Code chỉ cho gọi tool trong allowlist, chặn lời gọi trùng và luôn gán `ma_dot` từ phiên. Đánh giá: [reports/AGENT_LOOP_DANH_GIA_20261214.md](reports/AGENT_LOOP_DANH_GIA_20261214.md).

### Thành phần

- **RAG:** 192 chunk (QĐ 1851/BYT, GINA 2023); router 2 kho, dense (`bge-m3`) + BM25, RRF, rerank `bge-reranker-v2-m3`.
- **Cache hai tầng:** L1 Redis tra trước khi gọi LLM; L2 pgvector cho câu kiến thức và câu cá nhân đã seed ([ADR-001](docs-rebuild/decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md), [ADR-002](docs-rebuild/decisions/ADR-002-AGENTIC-PLAN-CACHING.md)).
- **Guardrails:** input guard, nhận diện dấu hiệu nguy hiểm bằng quy tắc, che PII trước khi gửi LLM, Output guard.
- **LLM:** OpenRouter là chính, Gemini dự phòng; model sinh câu và model nhỏ phân loại cấu hình trong `.env`.

Kết quả đo (RAG, cache, phân loại, an toàn, agent loop): [reports/TONG_HOP_DANH_GIA.md](reports/TONG_HOP_DANH_GIA.md).

## Mô hình dữ liệu

18 bảng; sơ đồ dưới đây là các bảng lõi. Đầy đủ cột và ràng buộc: [DATABASE_DESIGN.md](docs-rebuild/DATABASE_DESIGN.md).

```mermaid
erDiagram
    users |o--o| patients : "tài khoản"
    patients ||--o{ care_episodes : "đợt"
    users ||--o{ care_episodes : "bác sĩ phụ trách"
    care_episodes ||--o{ care_plans : "phiên bản kế hoạch"
    care_episodes ||--o{ observations : "check-in / triệu chứng"
    care_episodes ||--o{ medication_logs : "ghi nhận thuốc"
    observations ||--o{ screening_results : "sàng lọc"
    screening_results |o--o{ care_cases : "mở hồ sơ"
    care_episodes ||--o{ care_cases : "hồ sơ xử lý"
    users |o--o{ care_cases : "người xử lý"
    care_episodes ||--o{ care_events : "nhật ký"
    patients ||--o{ chat_conversations : "hội thoại"
    chat_conversations ||--o{ chat_messages : "tin nhắn"
    knowledge_documents ||--o{ knowledge_chunk_links : "chunk"
    medical_knowledge_chunks ||--o{ knowledge_chunk_links : "thuộc tài liệu"
    care_episodes ||--o{ ai_summaries : "tóm tắt"
    users ||--o{ notifications : "thông báo"
```

Ngoài ra có `query_cache_entries` (cache L2) và `agent_plan_templates` (plan cache), không nối khoá ngoại với bảng nghiệp vụ.

## Công nghệ

| Lớp | Công nghệ |
|---|---|
| Backend | Python 3.10, FastAPI, SQLAlchemy, Alembic, LangGraph |
| Dữ liệu | PostgreSQL 16 + pgvector (18 bảng), Redis 7 |
| Frontend | React 19, Vite 8, Tailwind 4, Playwright |
| Triển khai | Docker Compose (web, backend, db, redis) |

## Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `backend/src/modules/` | Backend theo `modules/<module>/<lớp>`: `assistant`, `knowledge`, `cache`, `care`, `cases`, `screening`, `observation`, `identity`, `notifications` |
| `backend/src/workers/` | Job nền: nhắc thuốc, phát hiện mất phản hồi, dọn cache, đồng hồ demo |
| `backend/tests/` | Test đơn vị, tích hợp (DB thật) và script đánh giá `eval/` |
| `frontend/` | Giao diện 4 cổng: bệnh nhân, điều dưỡng, bác sĩ, quản trị |
| `Data/`, `tests/eval/`, `tests/redteam/` | Tài liệu nguồn, chunk đã nhúng, golden dataset, bộ ca đánh giá và red-team |
| `pipeline/` | Nạp dữ liệu ban đầu (PDF → chunk → pgvector) |
| `reports/` | Báo cáo đánh giá, bắt đầu từ `TONG_HOP_DANH_GIA.md` |
| `docs-rebuild/` | Thiết kế hiện hành: phạm vi, chức năng, use case, CSDL, C4, ADR |
| `docs/` | Triển khai, kịch bản demo/thuyết trình, ôn tập, design handoff |
| `slides/` | Slide bảo vệ (Beamer) |

## Cách chạy

### Docker (một máy)

```bash
cp .env.prod.example .env.prod   # điền OPENROUTER_API_KEY, GEMINI_API_KEY, mật khẩu DB, JWT_SECRET
# lần đầu: đặt SEED_DEMO_DATA=true để có tài khoản demo
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
curl http://localhost/health     # giao diện: http://localhost
```

Chi tiết: [docs/DEPLOY.md](docs/DEPLOY.md).

### Phát triển (hot reload)

Tóm tắt, đầy đủ ở [HOW_TO_RUN_AND_SEED_DB.md](HOW_TO_RUN_AND_SEED_DB.md):

```bash
# Hạ tầng
docker run -d --name aftercare-postgres -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=aftercare_rebuild -p 5432:5432 pgvector/pgvector:pg16

# Backend (cần .env ở thư mục gốc, ít nhất một khoá LLM)
python3 -m venv venv && source venv/bin/activate
pip install -r requirements.txt -c requirements.lock
(cd backend && alembic upgrade head)
POSTGRES_DB=aftercare_rebuild python3 -m pipeline.ingest_to_pgvector
(cd backend && python -m scripts.seed_rebuild)
cd backend && uvicorn src.main:app --port 8000 --reload   # Swagger: /docs

# Frontend (terminal khác)
cd frontend && npm ci && npm run dev                      # http://localhost:5173
```

Tài khoản demo dùng mật khẩu `Demo@123` (đổi bằng `SEED_PASSWORD`). Không có GPU thì đặt `EMBEDDING_DEVICE=cpu`, `RERANKER_DEVICE=cpu`. Chỉ chạy 1 worker uvicorn vì scheduler chạy trong tiến trình API.

### Kiểm thử

```bash
cd backend && pytest                 # đơn vị và tích hợp (cần DB test)
cd frontend && npm run test:ui       # Playwright
```

Script đánh giá nằm trong `backend/tests/eval/` (ví dụ `run_agent_eval.py` cho agent loop).

## Tài liệu

- Thiết kế: [phạm vi](docs-rebuild/01-SCOPE.md) · [chức năng](docs-rebuild/02-FEATURES.md) · [use case](docs-rebuild/03-USE_CASES.md) · [cấu trúc backend](docs-rebuild/04-BACKEND-STRUCTURE.md) · [luồng dữ liệu](docs-rebuild/DATA_FLOW.md) · [CSDL 18 bảng](docs-rebuild/DATABASE_DESIGN.md) · [kiến trúc C4](docs-rebuild/C4Architecture/README.md)
- Đánh giá: [tổng hợp chỉ số](reports/TONG_HOP_DANH_GIA.md) · [agent loop](reports/AGENT_LOOP_DANH_GIA_20261214.md) · [đánh giá an toàn](docs-rebuild/EVALUATION_REPORT.md)
- Trình bày: [kịch bản demo](docs/KICH_BAN_VIDEO_DEMO.md)
- Lịch sử làm việc theo tuần: `Evidence/`, `BAO_CAO_TUAN/`

## Giới hạn hiện tại

- Chỉ hỗ trợ một bệnh lý (hen sau xuất viện); một đội điều dưỡng chung, chưa có ca trực 24/7 và bàn giao ca.
- Ngưỡng chuyên môn, thời hạn xử lý từng mức cảnh báo cần bác sĩ chốt.
- Output Guard dựa trên đối chiếu từ vựng nên còn điểm yếu; PolicyChecker bằng regex có recall thấp, phần còn lại do các lớp sau chặn (số liệu ở báo cáo tổng hợp).
- Nhãn của bộ đánh giá agent loop do AI viết, chưa có người duyệt.
