# Hướng dẫn chạy Aftercare-AI khi phát triển

Tài liệu này dành cho người muốn chạy backend và frontend riêng để sửa code (có hot reload).
Chỉ cần chạy thử toàn hệ thống thì dùng Docker Compose, xem mục "Cách chạy" trong `README.md` và `docs/DEPLOY.md`.

Thành phần:
1. **PostgreSQL 16 + pgvector**: dữ liệu nghiệp vụ (18 bảng) và kho vector tri thức.
2. **Redis 7** (không bắt buộc): cache L1, chỉ cần khi bật `CACHE_ENABLED=true`.
3. **Backend**: FastAPI, đồ thị chat LangGraph, embedding BAAI/bge-m3, reranker bge-reranker-v2-m3.
4. **Frontend**: React 19 + Vite 8 + Tailwind 4.
5. **Langfuse Cloud** (không bắt buộc): xem trace của các lời gọi LLM.

---

## 1. Yêu cầu

| Thành phần | Phiên bản đã kiểm thử | Ghi chú |
|---|---|---|
| Python | 3.10.12 | |
| Node.js | 22 | Vite 8 cần Node 20.19 trở lên |
| Docker, Docker Compose | 29.8, v5.5 | Để chạy PostgreSQL, Redis |
| GPU NVIDIA | Không bắt buộc | Không có GPU thì đặt `EMBEDDING_DEVICE=cpu`, `RERANKER_DEVICE=cpu` |

Cần ít nhất một khoá LLM: `OPENROUTER_API_KEY` hoặc `GEMINI_API_KEY`.

---

## 2. File cấu hình `.env` (thư mục gốc repo)

```bash
# LLM: OpenRouter là chính, Gemini là dự phòng
OPENROUTER_API_KEY=sk-or-v1-...
OPENROUTER_MODEL=google/gemini-3.7-flash   # model sinh câu trả lời
LLM_FAST_MODEL=openai/gpt-4o-mini          # model nhỏ: phân loại intent, trích triệu chứng
GEMINI_API_KEY=...
GEMINI_MODEL=gemini-3.5-flash

# Embedding, reranker
EMBEDDING_MODEL=BAAI/bge-m3
EMBEDDING_DIM=1024
EMBEDDING_DEVICE=cuda          # cpu nếu không có GPU
RERANKER_DEVICE=cuda           # cpu nếu không có GPU

# PostgreSQL: backend dùng DB REBUILD_POSTGRES_DB
POSTGRES_HOST=localhost
POSTGRES_PORT=5432
POSTGRES_USER=postgres
POSTGRES_PASSWORD=postgres
REBUILD_POSTGRES_DB=aftercare_rebuild

# Bảo mật
JWT_SECRET=chuoi-ngau-nhien-dai

# Không bắt buộc
CACHE_ENABLED=false            # true thì cần REDIS_URL
# REDIS_URL=redis://localhost:6379/0
# LANGFUSE_PUBLIC_KEY=... LANGFUSE_SECRET_KEY=... LANGFUSE_HOST=https://jp.cloud.langfuse.com
```

Danh sách đầy đủ và giá trị mặc định: `backend/src/core/config.py`.

---

## 3. Dựng PostgreSQL (và Redis nếu dùng cache)

```bash
docker run -d --name aftercare-postgres \
  -e POSTGRES_USER=postgres -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=aftercare_rebuild \
  -p 5432:5432 pgvector/pgvector:pg16

# chỉ khi CACHE_ENABLED=true
docker run -d --name aftercare-redis -p 6379:6379 redis:7-alpine
```

---

## 4. Cài backend

```bash
python3 -m venv venv
source venv/bin/activate                 # Windows: .\venv\Scripts\Activate.ps1
pip install --upgrade pip
pip install -r requirements.txt -c requirements.lock
```

`requirements.lock` khoá đúng phiên bản đã kiểm thử. Bỏ `-c requirements.lock` nếu muốn lấy bản mới nhất thoả `requirements.txt`.

---

## 5. Tạo bảng và nạp dữ liệu

Chạy theo thứ tự:

```bash
# 5.1 Tạo bảng bằng Alembic (bật extension vector, tạo 18 bảng và bảng chunk)
cd backend && alembic upgrade head && cd ..

# 5.2 Nạp 192 chunk tri thức đã embedding (Data/embedded_rag_chunks_bge_m3.json), chạy dạng module từ thư mục gốc
POSTGRES_DB=aftercare_rebuild python3 -m pipeline.ingest_to_pgvector

# 5.3 Nạp dữ liệu mô phỏng (tài khoản, bệnh nhân, đợt theo dõi) và đăng ký chunk thành tài liệu đã duyệt
cd backend && python -m scripts.seed_rebuild
```

- Phải chạy migration trước: trên DB trống, ingest chạy trước sẽ lỗi `vector type not found`.
- Script ingest đọc DB từ biến `POSTGRES_DB`, nên phải đặt `POSTGRES_DB=aftercare_rebuild` như trên.
- Chạy `seed_rebuild` từ thư mục `backend/`; chạy `python backend/scripts/seed_rebuild.py` sẽ lỗi `No module named 'src'`.
- Mật khẩu mặc định của tài khoản demo: `Demo@123` (đổi bằng biến `SEED_PASSWORD`).
- Cả hai script đều chạy lại được, không tạo bản ghi trùng.

---

## 6. Chạy backend

```bash
cd backend
uvicorn src.main:app --host 0.0.0.0 --port 8000 --reload
```

- API: `http://localhost:8000/api/v1`, Swagger: `http://localhost:8000/docs`.
- Lần tìm kiếm đầu tiên tải bge-m3 và reranker từ Hugging Face, mất vài phút.
- Chỉ chạy 1 worker: scheduler W01–W04 chạy trong tiến trình API, nhiều worker sẽ chạy trùng.

---

## 7. Chạy frontend

```bash
cd frontend
npm ci              # cài đúng phiên bản trong package-lock.json
npm run dev
```

Mở `http://localhost:5173`. Frontend gọi `http://localhost:8000/api/v1`; đổi bằng biến `VITE_API_URL`.

---

## 8. Langfuse (không bắt buộc)

Dự án dùng Langfuse Cloud, không cần chạy container trên máy.

1. Đăng nhập `https://jp.cloud.langfuse.com`, tạo project và tạo cặp khoá API.
2. Điền vào `.env`:

```bash
LANGFUSE_PUBLIC_KEY=...
LANGFUSE_SECRET_KEY=...
LANGFUSE_HOST=https://jp.cloud.langfuse.com   # đúng vùng của project
```

3. Khởi động lại backend. Mỗi lượt chat là một trace có span gốc `chat.turn`.

Không muốn gửi trace thì đặt biến môi trường `LANGFUSE_TRACING=false` khi chạy backend.

Vẫn có thể tự cài bằng `infra/langfuse` (tốn khoảng 2 GB RAM), khi đó đặt `LANGFUSE_HOST=http://localhost:3000` và dùng khoá của bản tự cài:

```bash
docker compose -p aftercare-langfuse -f infra/langfuse/docker-compose.yml up -d
docker compose -p aftercare-langfuse -f infra/langfuse/docker-compose.yml down   # tắt, giữ dữ liệu
```

---

## 9. Kiểm thử và đánh giá

```bash
cd backend
pytest                                   # test đơn vị; test integration tự bỏ qua nếu không có DB aftercare_rebuild_test
python -m tests.eval.run_screening_eval  # ví dụ một script đánh giá; kết quả ghi vào tests/eval/results/
```

Benchmark truy xuất RAG (4 cấu hình): `python3 scripts/benchmark_2_stores_configurations.py`, kết quả ở `reports/IR_BENCHMARK_REPORT.md`.
Tổng hợp mọi chỉ số đánh giá: `reports/TONG_HOP_DANH_GIA.md`.

---

## 10. Lỗi thường gặp

| Lỗi | Cách xử lý |
|---|---|
| `Connection refused` cổng 5432 | `docker ps`; container dừng thì `docker start aftercare-postgres` |
| `relation "medical_knowledge_chunks" does not exist` hoặc chat luôn trả "không có bằng chứng" | Chưa chạy bước 5.2 vào đúng DB `aftercare_rebuild` |
| `CUDA out of memory` khi nạp bge-m3 | Đặt `EMBEDDING_DEVICE=cpu`, `RERANKER_DEVICE=cpu` |
| Chat trả thông điệp dự phòng liên tục | Kiểm tra khoá LLM; OpenRouter hết hạn mức thì hệ thống chuyển sang Gemini |
| PowerShell chặn kích hoạt venv | `Set-ExecutionPolicy RemoteSigned -Scope CurrentUser` |
