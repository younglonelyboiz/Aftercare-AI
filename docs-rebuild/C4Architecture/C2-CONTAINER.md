# C2 — Container

[Danh mục C4](README.md) · [C1](C1-SYSTEM-CONTEXT.md) · [C3](C3-COMPONENT.md)

**Phạm vi:** phân rã Aftercare-AI của C1. Kho dữ liệu là ranh giới logic, không khẳng định mỗi kho một máy chủ.

```mermaid
flowchart TB
    USER["Person: Bệnh nhân / Điều dưỡng / Bác sĩ / Quản trị viên"]
    AI["External: Dịch vụ mô hình AI"]
    TRACE["External: Langfuse"]
    subgraph SYS["Software System: Aftercare-AI"]
        WEB["WEB — React / Vite<br/>Giao diện theo vai trò, form, chat, danh sách việc"]
        API["API — Python / FastAPI<br/>Quyền, nghiệp vụ, sàng lọc, RAG, guardrails, cache"]
        WORK["WORKER — Python (cron)<br/>Nhắc, mất phản hồi, sàng lọc bù, dọn cache L2"]
        DB[("DB — PostgreSQL, 17 bảng mới<br/>Đợt, kế hoạch, quan sát, hồ sơ, chat, tri thức, cache L2, plan cache")]
        VEC[("VECTOR — pgvector<br/>medical_knowledge_chunks (giữ nguyên)")]
        L1[("CACHE-L1 — Redis<br/>Exact match, TTL")]
        FILE[("FILES — Kho tài liệu nguồn")]
    end
    USER -->|"HTTPS"| WEB
    WEB -->|"HTTPS JSON, polling thông báo"| API
    API -->|"SQL: nghiệp vụ, sàng lọc, chat, L2 semantic lookup"| DB
    API -->|"Vector search, lọc theo tài liệu đã duyệt"| VEC
    API -->|"Exact lookup/ghi/xóa"| L1
    API -->|"Đọc tài liệu theo quyền"| FILE
    API -->|"HTTPS qua Model Gateway"| AI
    API -->|"Trace đã lọc, bất đồng bộ"| TRACE
    WORK -->|"SQL: đọc kế hoạch, ghi notifications/care_cases/screening_results, dọn L2"| DB
    classDef app fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef data fill:#dcfce7,stroke:#15803d,color:#111827
    classDef outside fill:#f3f4f6,stroke:#6b7280,color:#111827
    class WEB,API,WORK app
    class DB,VEC,FILE,L1 data
    class USER,AI,TRACE outside
```

## Trách nhiệm từng container

| ID | Trách nhiệm | Ranh giới |
|---|---|---|
| WEB | Màn hình bốn vai trò, form, chat, lịch sử, danh sách việc | Chỉ gọi API. Ẩn nút không thay kiểm tra quyền ở API. |
| API | Xác thực (JWT), quyền theo đối tượng, nghiệp vụ, sàng lọc đồng bộ, pipeline AI (intent → cache → plan cache → tool/RAG → LLM → guard), vô hiệu cache | Một ứng dụng chia module. |
| WORKER | W01 nhắc, W02 mất phản hồi, W03 sàng lọc bù, W04 dọn L2 và mẫu kế hoạch hết hạn | Dùng chung thư viện module với API, không gọi vòng qua HTTP. Không gọi AI. |
| DB | 17 bảng mới trong [DATABASE_DESIGN.md](../DATABASE_DESIGN.md), gồm `query_cache_entries` (L2) và `agent_plan_templates` (plan cache, [ADR-002](../decisions/ADR-002-AGENTIC-PLAN-CACHING.md)) | Nguồn sự thật. Mỗi module ghi bảng của mình. |
| VECTOR | Kho chunk/embedding cũ 1024 chiều | Chỉ đọc; không re-embed. |
| CACHE-L1 | Đáp án kiến thức chung, khóa = hash câu chuẩn hóa + versions | Redis lỗi = MISS. Không PHI, không vector. TTL tự dọn. |
| FILES | Tài liệu gốc theo phiên bản | Bất biến theo phiên bản để citation cũ không sai. |

L2 vẽ chung trong DB vì là một bảng PostgreSQL/pgvector; VECTOR vẽ riêng để nhấn mạnh kho cũ chỉ đọc. Có thể cùng một PostgreSQL vật lý.

## Tương tác chính

1. **Duyệt kế hoạch:** WEB → API → DB, một giao dịch đổi phiên bản + kích hoạt đợt + `care_events`.
2. **Phiếu/triệu chứng:** API lưu `observations` (+ `medication_logs`), chạy quy tắc ngay, ghi `screening_results` + `care_cases` (khóa `khoa_chuyen_ho_tro`). Hướng dẫn khẩn trả ngay. Lỗi thì W03 chạy bù.
3. **Hỏi đáp:** API kiểm tra quyền và intent → L1 → L2 → plan cache (bỏ bước planner LLM khi hit) → tool/VECTOR → AI → Output Guard → lưu `chat_messages` kèm citations và số liệu AI.
4. **Nhắc và mất phản hồi:** WORKER tính từ `care_plans.noi_dung`, ghi `notifications`/`care_cases` với khóa chống trùng. WEB đọc bằng polling.
5. **Nhận việc:** `UPDATE ... WHERE nguoi_xu_ly_id IS NULL`, chỉ một người thắng.

## Lỗi và ranh giới tin cậy

- Lưu lỗi: UI báo chưa gửi, thử lại cùng `khoa_chong_trung`. Hướng dẫn khẩn vẫn hiển thị.
- AI timeout hoặc thiếu nguồn: trả lời dự phòng; form báo triệu chứng vẫn hoạt động.
- Worker dừng: nhắc trễ, sàng lọc bù trễ; sàng lọc đồng bộ và hướng dẫn khẩn không phụ thuộc worker.
- Dịch vụ AI chỉ nhận ngữ cảnh tối thiểu đã giảm định danh.
- **Vô hiệu cache:** giao dịch DB tăng `phien_duyet` + đặt `vo_hieu_luc` cho L2; sau commit xóa key L1 (best-effort, không cùng giao dịch được). Mỗi hit kiểm tra lại `phien_duyet`, nên không phụ thuộc Redis hay worker.

Không chỉ định hạ tầng triển khai ở mức này.
