# C2 — Container

[Danh mục C4](README.md) · [C1](C1-SYSTEM-CONTEXT.md) · [C3](C3-COMPONENT.md)

**Phạm vi:** phân rã Software System Aftercare-AI của C1. Công nghệ là đề xuất kế thừa nền dự án. Các kho dữ liệu dưới đây là ranh giới logic; không khẳng định mỗi kho là một máy chủ riêng.

```mermaid
flowchart TB
    USER["Person: Bệnh nhân / Điều dưỡng / Bác sĩ / Quản trị viên"]
    AI["External Software System: Dịch vụ mô hình AI"]
    TRACE["External Software System: Langfuse — AI telemetry"]
    subgraph SYS["Software System: Aftercare-AI"]
        WEB["WEB — Container: Ứng dụng web<br/>React / Vite<br/>Giao diện theo vai trò, form, chat, danh sách việc"]
        API["API — Container: Backend API<br/>Python / FastAPI<br/>Quyền truy cập, nghiệp vụ, sàng lọc và RAG"]
        WORK["WORKER — Container: Tiến trình nền (Cron)<br/>Python<br/>Sinh lịch bổ sung, phát hành nhắc, kiểm tra mất phản hồi, phục hồi sàng lọc"]
        DB[("DB — Container: Kho nghiệp vụ<br/>PostgreSQL — 27 bảng mới<br/>Đợt, kế hoạch, nhiệm vụ, xử lý, chat, thông báo, audit")]
        VEC[("VECTOR — Container: Kho tri thức hiện có<br/>PostgreSQL / pgvector<br/>Các đoạn nguồn và embedding được giữ lại")]
        L1[("CACHE-L1 — Container: Cache exact match<br/>Redis<br/>Đáp án kiến thức chung có TTL, không lưu vector")]
        L2[("CACHE-L2 — Container: Cache ngữ nghĩa<br/>PostgreSQL / pgvector — bảng query_cache_entries<br/>Embedding câu hỏi chung, đáp án và source_snapshot JSONB")]
        FILE[("FILES — Container: Kho tài liệu nguồn<br/>Kho tệp được kiểm soát<br/>Nội dung gốc để xem và đối chiếu trích dẫn")]
    end
    USER -->|"Sử dụng qua trình duyệt / HTTPS"| WEB
    WEB -->|"HTTPS JSON: gửi lệnh, đọc trạng thái và thông báo"| API
    API -->|"SQL: giao dịch nghiệp vụ, chống trùng, sàng lọc, audit và nguồn"| DB
    API -->|"SQL/vector search: đọc đoạn có nguồn hợp lệ"| VEC
    API -->|"Đọc tệp theo quyền qua storage adapter"| FILE
    API -->|"HTTPS: gọi mô hình qua gateway"| AI
    WORK -->|"SQL: đọc lịch/lease, tạo nhắc, kiểm tra mất phản hồi và phục hồi"| DB
    API -->|"Redis protocol: exact lookup/write/xóa khi thu hồi"| L1
    API -->|"SQL/vector: semantic lookup/write và vô hiệu đồng bộ khi thu hồi"| L2
    WORK -->|"Dọn bổ sung entry hết hạn/thu hồi (W08)"| L1
    WORK -->|"Dọn bổ sung entry hết hạn (W08)"| L2
    API -->|"Trace đã lọc, bất đồng bộ"| TRACE
    WORK -->|"Trace AI nếu có, bất đồng bộ"| TRACE
    classDef app fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef data fill:#dcfce7,stroke:#15803d,color:#111827
    classDef outside fill:#f3f4f6,stroke:#6b7280,color:#111827
    class WEB,API,WORK app
    class DB,VEC,FILE,L1,L2 data
    class USER,AI,TRACE outside
```

## Trách nhiệm từng container

| ID | Trách nhiệm và dữ liệu | Ranh giới |
|---|---|---|
| WEB | Màn hình bốn vai trò, form check-in, chat, lịch sử, danh sách việc và xử lý cảnh báo | Gọi API; không truy cập trực tiếp database hoặc AI. Ẩn nút theo vai trò không thay thế kiểm tra quyền ở API. |
| API | Xác thực, quyền theo đối tượng, nghiệp vụ, sàng lọc đồng bộ tức thời, sinh nhiệm vụ đầu đợt, RAG, nội dung nguồn và vô hiệu cache | Một ứng dụng chia module; không tạo service riêng cho từng bảng hoặc từng vai trò. |
| WORKER | Chạy lịch định kỳ: sinh/cập nhật nhiệm vụ bổ sung, phát hành/retry thông báo trong ứng dụng, kiểm tra mất phản hồi, phục hồi sàng lọc chưa hoàn thành | Tiến trình riêng, dùng chung thư viện nghiệp vụ với API. Không gọi vòng qua HTTP vào API để sửa dữ liệu. |
| DB | Mô hình 27 bảng mới trong DATABASE_DESIGN.md: metadata tài liệu/rule, liên kết vector, citation, sàng lọc, xử lý, thông báo và audit | Nguồn sự thật nghiệp vụ. API và worker ghi qua module sở hữu cùng quy tắc, không tùy ý cập nhật bảng chéo. |
| VECTOR | Kho chunk/embedding cũ (`medical_knowledge_chunks`) | Giữ nguyên dữ liệu; chưa lên kế hoạch re-embed hoặc di chuyển. API lọc theo phiên bản nguồn được duyệt và kiểm tra lại kết quả trước dùng. |
| CACHE-L1 | Redis, khóa câu chuẩn hóa và phiên bản; đáp án chung có TTL | Cache lỗi thành MISS. Không PHI, vector, quyết định nghiệp vụ hoặc khóa chống trùng chính. |
| CACHE-L2 | Bảng `query_cache_entries` mới (lưu `source_snapshot jsonb`), vector câu hỏi chung 1024 chiều | Tách logic khỏi VECTOR được giữ nguyên; vị trí PostgreSQL vật lý có thể chung, chưa quyết định topology. |
| FILES | Tài liệu gốc tương ứng phiên bản nguồn | Backend cấp nội dung theo quyền; cơ chế lưu bất biến hoặc định danh phiên bản cần được triển khai để không làm sai citation cũ. |

## Tương tác chính và tính nhất quán

1. **Tiếp nhận và duyệt kế hoạch:** quyền tiếp nhận được cấp riêng cho phép tạo đợt nháp + gắn bác sĩ phụ trách (`ma_bac_si_phu_trach`) + audit cùng giao dịch; sau đó kiểm tra quyền bác sĩ theo đợt. WEB → API → DB lưu bản duyệt và kích hoạt đợt trong cùng giao dịch. API (và W02 định kỳ) sinh nhiệm vụ chống trùng qua `khoa_lan_thuc_hien`. WEB đọc được trạng thái qua API.
2. **Check-in và triệu chứng:** WEB → API kiểm tra quyền, cấu trúc JSONB qua Pydantic schema và mã chống trùng trực tiếp trên `checkins`/`symptom_reports`. API lưu dữ liệu + `screening_jobs` trong một giao dịch trước, rồi nhận lease chạy quy tắc đồng bộ ngay. Hướng dẫn khẩn không chờ giao dịch chuyển hồ sơ; trạng thái lưu và chuyển được hiển thị riêng. Hai đường (API và W05 phục hồi) dùng chung khóa `screen:{loai_nguon}:{ma_nguon}:{lan_danh_gia}`; phiên quy tắc/bản chụp chốt một lần. Lease có phiên sở hữu chặn kết quả cũ ghi muộn. Thành công, ánh xạ chuyển hỗ trợ unique (`case_sources.khoa_chuyen_ho_tro`), hồ sơ `care_cases` và nguồn ghi cùng giao dịch; worker đọc kết quả đã commit khi retry. Xem [DB mục 9.1](../DATABASE_DESIGN.md#91-ràng-buộc-nghiệp-vụ-và-giao-dịch-chính).
3. **Hỏi đáp:** WEB → API kiểm tra quyền/ngữ cảnh/safety/policy. Chỉ kiến thức chung đủ whitelist mới tra CACHE-L1 rồi CACHE-L2; hit còn phải xác minh nguồn duyệt/hiệu lực/phiên/hash và Output Guard. MISS hoặc lỗi cache đi RAG; câu cá nhân bỏ qua cả cache. WEB → API → DB lấy kế hoạch/ngữ cảnh được phép; API → VECTOR lấy bằng chứng hợp lệ; API → AI nếu đủ điều kiện. API kiểm tra đầu ra, lưu tin nhắn/citation rồi trả kết quả. Xem nguồn đi qua API → FILES. Write-back chỉ đáp án chung sinh trong ngữ cảnh cô lập và kiểm tra lại nguồn; mọi hit vẫn lưu tin/citation/audit.
4. **Nhắc và mất phản hồi:** WORKER đọc nhiệm vụ và bản ghi `notifications` (`CHO_PHAT_HANH`), cập nhật phát hành (`DA_PHAT_HANH`) hoặc ghi `so_lan_thu`/`loi_gan_nhat` ngay trên `notifications`; WEB đọc qua API theo chu kỳ. Thông báo đã phát hành không đồng nghĩa người dùng đã đọc. Khi thêm SMS/email cần adapter, kết quả gửi và chính sách retry riêng.
5. **Nhận việc và đánh giá bác sĩ:** WEB → API → DB dùng cập nhật có điều kiện trên `care_cases` (`trang_thai = 'CHO_NHAN'`, `nguoi_xu_ly_id IS NULL` và `phien_ban_cap_nhat`). Hai yêu cầu nhận cùng hồ sơ không cùng thành công; đánh giá chuyên môn lưu trên `clinical_reviews` và không làm điều dưỡng mất quyền điều phối hồ sơ.

Các tác vụ phục hồi dùng lease trên `screening_jobs` và truy vấn có điều kiện trên `notifications` / `task_occurrences` (không dùng bảng `outbox_events` riêng). Lỗi lặp lại được lưu trực tiếp vào `loi_gan_nhat` để vận hành xem và xử lý, không âm thầm mất việc. Polling là lựa chọn đơn giản cho MVP; WebSocket/SSE có thể bổ sung khi có yêu cầu độ trễ, chưa là phụ thuộc bắt buộc.

## Lỗi và ranh giới tin cậy

- Mất mạng/lưu lỗi: giao diện báo chưa gửi thành công, thử lại cùng `khoa_chong_trung`; không hiển thị dữ liệu là đã lưu. Hướng dẫn khẩn đã được duyệt có thể hiển thị độc lập, không chờ lưu thành công.
- AI timeout hoặc thiếu nguồn: phản hồi dự phòng, giữ khả năng gửi form và tiếp nhận cảnh báo. Không cho LLM tự ghi kế hoạch hoặc đóng hồ sơ xử lý.
- Worker dừng: các nhiệm vụ chờ sinh thêm hoặc thông báo chờ phát hành còn trạng thái trong DB (`CHO_PHAT_HANH`, `CHO_CHAY`), thể hiện độ trễ/lỗi. Sàng lọc tức thời và hướng dẫn khẩn không phụ thuộc lịch chạy worker.
- Trình duyệt là phía không tin cậy; API kiểm tra quyền với từng đối tượng. DB/VECTOR/FILES không công khai cho trình duyệt.
- Dịch vụ AI ngoài hệ thống chỉ nhận ngữ cảnh cần thiết, đã giảm định danh; không nhận thông tin xác thực, toàn bộ hồ sơ hay quyền database.

**Invalidate cache:** API đổi duyệt/thu hồi/hiệu lực tài liệu trong DB, tăng `phien_duyet`, cập nhật dấu thời gian `vo_hieu_luc` trên `query_cache_entries` (qua `source_snapshot jsonb`) và xóa L1 đồng bộ trong một luồng; `W08` dọn bổ sung định kỳ nếu cần. Mỗi hit vẫn kiểm tra registry hiện hành trước dùng/trả lời nên không phụ thuộc tốc độ worker hoặc TTL; registry lỗi không được phục vụ hit. [ADR-001](../decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md) áp dụng cho bản xây lại, cache mặc định tắt đến khi đạt gate; L2 không sửa bảng tri thức cũ.

Không chỉ định AWS, số replica, broker hoặc topology mạng trong C2 này. Đó là nội dung deployment khi có yêu cầu vận hành cụ thể.

**Rút gọn DB:** **28 bảng** (27 mới + 1 vector cũ). Bỏ `outbox_events` và `submission_requests`: chống trùng qua `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung` ngay trên bảng gửi dữ liệu; W03 cập nhật trạng thái phát hành và bộ đếm retry ngay trên `notifications`. A06 ghi kết quả cuối trên `screening_jobs`; A07 giữ khóa chuyển hỗ trợ unique trên `case_sources`, cùng giao dịch tạo/liên kết `care_cases` và `clinical_reviews`. Ca trực 24/7 và bàn giao ca hoãn sang Hướng phát triển. Langfuse giữ trace; audit nghiệp vụ vẫn thuộc DB.

Quản lý tái khám ngoài phạm vi. Tiếp nhận sau tái khám tạo đợt nháp mới cùng bệnh nhân và gắn bác sĩ phụ trách, sau đó bác sĩ lập/duyệt kế hoạch mới; việc mở của đợt cũ vẫn theo quy trình xử lý/kết thúc đợt.
