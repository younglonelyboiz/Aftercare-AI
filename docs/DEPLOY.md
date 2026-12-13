# Triển khai production bằng Docker

Một máy chủ chạy cả hệ thống (ví dụ AWS Lightsail 8 GB / EC2 `t3.large`), không cần GPU.

| Service | Image | Vai trò |
|---|---|---|
| `web` | `frontend/Dockerfile` (node build → nginx) | Phục vụ giao diện, proxy `/api` tới backend (cùng origin nên cookie đăng nhập hoạt động), tắt đệm cho SSE `/chat/stream` |
| `backend` | `backend/Dockerfile` (venv builder → slim runtime) | FastAPI, 1 worker (scheduler chạy trong tiến trình), torch bản CPU, tự chạy `alembic upgrade head` khi khởi động |
| `db` | `pgvector/pgvector:pg16` | Dữ liệu + vector |
| `redis` | `redis:7-alpine` | Query cache L1 |

Volume: `pgdata` (DB), `hf-models` (bge-m3 + reranker, ~4,5 GB, tải lần đầu), `knowledge-files` (PDF đã tải lên).

## Các bước

```bash
# 1. Cấu hình
cp .env.prod.example .env.prod      # điền OPENROUTER_API_KEY, mật khẩu DB, JWT_SECRET, CORS_ORIGINS

# 2. Build và chạy
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build

# 3. Đưa dữ liệu tri thức (các chunk đã embedding) từ máy dev lên: không phải embedding lại
pg_dump -h localhost -U postgres -Fc aftercare_rebuild > aftercare.dump        # trên máy dev
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
  pg_restore -U aftercare -d aftercare_rebuild --clean --if-exists --no-owner < aftercare.dump

# 4. Kiểm tra
curl http://localhost/health
docker compose -f docker-compose.prod.yml logs -f backend
```

Chỉ muốn dữ liệu demo thay vì bản dump: đặt `SEED_DEMO_DATA=true` ở lần chạy đầu.

## Lưu ý

- Lần gọi tìm kiếm đầu tiên tải model từ Hugging Face vào volume `hf-models` (vài phút); các lần sau dùng lại.
- Tải PDF lên: mặc định bộ đọc `verified_docling` (Docling đọc từng trang + bộ chia theo trang của corpus 192). Đo trên PDF BYT 48 trang: **CPU khoảng 11,5 phút, GPU RTX 3050 khoảng 47 giây**. Xử lý chạy nền, bản cũ vẫn phục vụ; xong thì tài liệu ở trạng thái *Chờ duyệt*. Máy không có tesseract vẫn chạy được, trang nghi lỗi lớp chữ được gắn cảnh báo để người duyệt đối chiếu.
- Doc2Query mặc định bật: mỗi lần tải PDF gọi LLM (`KNOWLEDGE_D2Q_MODEL`, mặc định `google/gemini-2.5-flash-lite` qua OpenRouter) sinh câu hỏi cho từng đoạn, dùng cho BM25. Cần `OPENROUTER_API_KEY` còn hạn; nếu LLM lỗi, tài liệu vẫn nhập được nhưng không có câu hỏi. Tắt bằng `KNOWLEDGE_D2Q=0` / `IR_D2Q=0`. Corpus có sẵn: chạy `python -m scripts.load_d2q_questions --apply` một lần.
- Chạy trên CPU: đặt `RERANK_CANDIDATES=10` (đã có trong `.env.prod.example`) để giảm độ trễ rerank.
- HTTPS: đặt Caddy hoặc nginx + Let's Encrypt trước cổng 80, rồi để `COOKIE_SECURE=true` và `CORS_ORIGINS=https://<tên miền>`.
- Không tăng số worker uvicorn: scheduler W01–W04 sẽ chạy trùng.
- `.env.prod` đã nằm trong `.gitignore`.

## Giới hạn request (nginx, `deploy/nginx.conf`)

| Đường dẫn | Giới hạn mỗi IP | Lý do |
|---|---|---|
| `/api/v1/auth/login`, `/auth/demo-login` | 5/phút, dồn tối đa 5 | Chống dò mật khẩu |
| `/api/v1/chat`, `/chat/stream` | 10/phút, dồn tối đa 5 | Mỗi tin gọi LLM, tốn tiền |
| `/api/...` còn lại | 20/giây, dồn tối đa 40 | Chống flood |
| Kết nối đồng thời | 30 | Cùng timeout 15 s cho header/body để chống slowloris |

Vượt giới hạn trả `429` kèm JSON `too_many_requests`.

Nếu đặt Cloudflare, Caddy hoặc load balancer phía trước, nginx sẽ thấy IP của proxy thay vì IP người dùng: thêm `set_real_ip_from <dải IP proxy>;` và `real_ip_header X-Forwarded-For;` (hoặc `CF-Connecting-IP`) để giới hạn vẫn tính theo từng người.
