# C3 — Component

[Danh mục C4](README.md) · [C2](C2-CONTAINER.md)

**Phạm vi:** phóng to container API và WORKER ở C2. Các component là module Python trong ứng dụng tương ứng; mũi tên nội bộ là lời gọi hàm/interface, không phải HTTP giữa microservice. Tên dưới đây là đề xuất tổ chức bản xây lại, không khẳng định có sẵn trong code.

## 1. Backend API — các component nghiệp vụ

```mermaid
flowchart TB
    WEB["Container ngoài phạm vi: WEB"]
    DB[("Container ngoài phạm vi: DB / PostgreSQL")]
    subgraph API["Container: API — Python / FastAPI"]
        HTTP["A01 — HTTP Controllers<br/>Kiểm tra request, định tuyến và mã chống trùng"]
        AUTH["A02 — Identity and Access<br/>Phiên, vai trò, quyền theo đối tượng"]
        PLAN["A03 — Care Plan and Episode<br/>Phiên bản, duyệt và vòng đời đợt"]
        TASK["A04 — Task and Medication<br/>Nhiệm vụ, thuốc và phản hồi"]
        OBS["A05 — Observation Intake<br/>Phiếu JSONB, triệu chứng JSONB và tin gốc"]
        RULE["A06 — Screening<br/>Quy tắc, căn cứ và kết quả sàng lọc"]
        CASE["A07 — Case Management<br/>Nhận việc độc quyền, đánh giá bác sĩ, xử lý"]
        CHAT["A09 — Conversation and AI<br/>Hỏi đáp, làm rõ và tóm tắt có nguồn"]
        SOURCE["A10 — Knowledge and Rule Registry<br/>Phiên bản tài liệu/rule, duyệt và vô hiệu cache"]
        CACHE["A16 — Knowledge Query Cache<br/>L1 Redis và L2 query_cache_entries"]
        STORE["A11 — Persistence and Unit of Work<br/>Repository theo module, giao dịch và audit"]
    end
    WEB -->|"HTTPS JSON"| HTTP
    HTTP -->|"Xác thực và kiểm tra phạm vi đối tượng"| AUTH
    HTTP -->|"Lệnh kế hoạch và vòng đời"| PLAN
    HTTP -->|"Xác nhận thuốc; đọc thông báo"| TASK
    HTTP -->|"Gửi form hoặc báo cáo"| OBS
    HTTP -->|"Nhận việc và ghi xử lý"| CASE
    HTTP -->|"Tin nhắn và yêu cầu tóm tắt"| CHAT
    HTTP -->|"Xem nguồn / thao tác quản trị được cấp quyền"| SOURCE
    PLAN -->|"Rà việc mở trước kết thúc"| CASE
    PLAN -->|"Kiểm tra vai trò bác sĩ phụ trách"| AUTH
    CASE -->|"Yêu cầu bác sĩ xác nhận bản kế hoạch mới"| PLAN
    TASK -->|"Hỗ trợ mất phản hồi qua khóa chuyển hỗ trợ"| CASE
    CHAT -->|"Chuyển hỗ trợ khi xác định được đợt hợp lệ"| CASE
    CHAT -->|"Đọc nhiệm vụ, thuốc theo phạm vi"| TASK
    CHAT -->|"Đọc phiếu, dữ kiện và nguồn làm tóm tắt"| OBS
    CHAT -->|"Đọc kết quả sàng lọc đúng phạm vi"| RULE
    CHAT -->|"Đọc xử lý, đánh giá bác sĩ, việc tiếp theo theo quyền"| CASE
    PLAN -->|"Điều phối thay đổi nhiệm vụ tương lai"| TASK
    OBS -->|"Đánh giá dữ kiện chuẩn hóa"| RULE
    RULE -->|"Đọc phiên bản quy tắc hợp lệ"| SOURCE
    RULE -->|"Tạo hoặc liên kết hồ sơ theo kết quả"| CASE
    SOURCE -->|"Vô hiệu cache L1/L2 đồng bộ khi thu hồi nguồn"| CACHE
    CACHE -->|"Đọc/ghi L2 qua repository"| STORE
    CHAT -->|"Chuyển triệu chứng vào cùng luồng form"| OBS
    CHAT -->|"Đọc kế hoạch hiện hành được phép"| PLAN
    CHAT -->|"Tra nguồn đã duyệt"| SOURCE
    AUTH -->|"Đọc tài khoản và phạm vi quyền"| STORE
    PLAN -->|"Lưu phiên bản, đợt và audit"| STORE
    TASK -->|"Lưu nhiệm vụ và phản hồi"| STORE
    OBS -->|"Lưu dữ kiện và liên kết nguồn"| STORE
    RULE -->|"Lưu kết quả và căn cứ"| STORE
    CASE -->|"Lưu trạng thái, đánh giá bác sĩ và lịch sử"| STORE
    CHAT -->|"Lưu hội thoại, citation và tóm tắt"| STORE
    SOURCE -->|"Lưu metadata và trạng thái duyệt"| STORE
    STORE -->|"SQL / transaction"| DB
    TRACE["External Software System: Langfuse"]
    CHAT -->|"Xuất trace AI đã lọc bất đồng bộ qua adapter"| TRACE
```

A11 gom các repository vào một nút để sơ đồ dễ đọc; không phải một module nghiệp vụ được phép sửa mọi bảng. Mỗi module sở hữu repository của mình. Giao dịch xuyên module dùng chung Unit of Work và gọi interface, không đọc/ghi bảng module khác tùy ý. Riêng thao tác gửi phiếu định kỳ kèm tick thuốc, `A01` (endpoint check-in) điều phối `A05` và `A04` trong cùng một Unit of Work `A11` để bảo đảm nguyên tử toàn bộ lần gửi (không lưu nửa chừng). A02 đọc bác sĩ phụ trách đợt từ A03 và điều dưỡng xử lý hồ sơ từ A07 để kiểm tra quyền; sơ đồ thể hiện qua lớp persistence để tránh lặp các cạnh đọc. *(Component `A08` — Ca trực và Bàn giao ca được hoãn cùng `UC-SH-01` sang Hướng phát triển; giữ nguyên mã `A09`–`A16`.)*

## 2. Trách nhiệm, dữ liệu và use case

| ID | Trách nhiệm và dữ liệu sở hữu | Use case / chức năng |
|---|---|---|
| A01 | Chuẩn hóa đầu vào; chuyển authenticated context; ánh xạ lỗi; nhận diện mã chống trùng | Mọi API |
| A02 | Tài khoản, phiên và chính sách truy cập; kiểm tra quyền theo bệnh nhân, vai trò và đợt theo dõi; quyền tiếp nhận ban đầu được cấp riêng | F-01, xuyên suốt |
| A03 | Đợt (`care_episodes` kèm `ma_bac_si_phu_trach` và quyết định kết thúc/gia hạn), phiên bản kế hoạch, mục/chi tiết thuốc; ghi `audit_events` khi tạo/đổi bác sĩ phụ trách | UC-CP-01, UC-EP-01, phần cập nhật kế hoạch của UC-DR-01 |
| A04 | Quy tắc lịch (`khung_gio`/`thu_trong_tuan` JSONB trên `item_schedules`), nhiệm vụ từng lần, phản hồi thuốc; đọc thông báo | UC-RM-01 |
| A05 | Phiếu (`checkins.answers` JSONB), báo cáo triệu chứng (`symptom_reports.findings` JSONB) và liên kết tin gốc; kiểm định schema Pydantic cố định cho hen; tách `CHUA_DO`/`0` | UC-CI-01, UC-SY-01 |
| A06 | Lần sàng lọc (`screening_jobs`) với một kết quả cuối cùng, bộ đếm retry, lease, bản chụp và liên kết phiên bản quy tắc do A10 quản lý; không sử dụng LLM làm quyết định cuối | F-08, UC-CI-01, UC-SY-01 |
| A07 | Hồ sơ xử lý (`care_cases` gồm `nguoi_xu_ly_id`, hướng dẫn tiếp theo, hạn và bằng chứng), khóa chuyển hỗ trợ unique trên `case_sources`, lịch sử `case_events` và đánh giá bác sĩ `clinical_reviews`; nhận việc nguyên tử | UC-AL-01, UC-DR-01; tiếp nhận UC-NR-01 |
| A09 | Hội thoại, tin nhắn, nguồn trích dẫn và tóm tắt `ai_summaries` (với `source_refs jsonb`); điều phối các bước AI | UC-QA-01, phần chat của UC-SY-01, F-15 |
| A10 | Phiên bản tài liệu RAG (`knowledge_releases`), bộ quy tắc (`ruleset_versions`), trạng thái/phiên duyệt, liên kết chunk và quyền xem nguồn; đồng bộ gọi A16 vô hiệu cache khi thu hồi nguồn | F-16, hỗ trợ UC-QA-01 |
| A11 | Giao dịch, repository, `audit_events` và cơ chế lease/chống trùng; A04/A05 sở hữu `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung` ngay trên bảng gửi dữ liệu; A06/A07 sở hữu ý nghĩa khóa tác vụ | Xuyên suốt |
| A16 | Cache knowledge chung: L1 Redis, L2 `query_cache_entries` (chứa `source_snapshot jsonb`); kiểm tra nguồn qua A10 và đầu ra qua A15 | UC-QA-01, ADR-001 |

Module nghiệp vụ phải kiểm tra policy của A02 tại điểm thực thi lệnh, kể cả khi được gọi từ module khác; không chỉ dựa vào controller. Worker sử dụng danh tính hệ thống bị giới hạn theo tác vụ và giữ người khởi tạo trong audit.

**Phạm vi đọc của A09:** dùng interface có kiểm tra quyền của A03 (kế hoạch/đợt), A04 (nhiệm vụ, ghi nhận thuốc), A05 (phiếu JSONB/triệu chứng JSONB), A07 (nguồn, sàng lọc thông qua A06, lịch sử, đánh giá bác sĩ). A09 chỉ đọc dữ liệu cần cho bệnh nhân/đợt hoặc công việc người gọi được phép; bản tóm tắt lưu danh sách ID trong `source_refs jsonb`, không mở quyền đọc toàn bộ DB. Cần kết quả sàng lọc thì A09 gọi read interface A06, không lấy qua JSON tùy ý. Các cạnh sơ đồ là quan hệ phụ thuộc interface, không chu trình gọi lại vô hạn: A07 gọi A03 khi cần quyết định kế hoạch, A03 gọi A07 khi rà việc để đóng đợt, mỗi lệnh có điểm điều phối riêng.

**Sở hữu định nghĩa:** A10 ghi/duyệt `knowledge_releases`, `knowledge_chunk_links` và `ruleset_versions`. A05 sở hữu `checkins` (`answers` JSONB), `symptom_reports` (`findings` JSONB) và `symptom_message_links`, kiểm định cấu trúc bằng schema Pydantic cố định cho bệnh lý hen ngay trong A05 (không cần bảng `form_versions` / `clinical_field_definitions` động). A03 tham chiếu nội dung hướng dẫn trên `plan_items` mà không phụ thuộc bảng biểu mẫu động. W02/W05 dùng cùng interface A10 qua thư viện dùng chung.

## 3. Chi tiết đường AI trong container API

Sơ đồ này vẫn ở mức C3 của API, tách các component hỗ trợ A09 để dễ đọc; không phải mức C4 Code. A09 ở sơ đồ trên là đầu mối điều phối.

```mermaid
flowchart LR
    DB[("Container: DB")]
    L1[("Container: CACHE-L1 / Redis")]
    L2[("Container: CACHE-L2 / pgvector bảng mới")]
    VEC[("Container: VECTOR")]
    FILE[("Container: FILES")]
    AI["External System: Dịch vụ mô hình AI"]
    subgraph API["Container: API — góc nhìn AI và tri thức"]
        CHAT["A09 — Conversation and AI<br/>Điều phối chat, làm rõ và tóm tắt"]
        INPUT["A12 — Input and Intent Guard<br/>Phân biệt lời kể, phủ định, giả định và câu hỏi"]
        OBS["A05 — Observation Intake<br/>Dữ kiện có nguồn và sàng lọc chung"]
        RET["A13 — Retrieval and Evidence<br/>Hybrid search, rerank, kiểm tra bằng chứng"]
        REG["A10 — Knowledge and Rule Registry<br/>Nguồn được duyệt, phiên bản và tệp gốc"]
        PLAN["A03 — Care Plan and Episode<br/>Kế hoạch cá nhân theo quyền"]
        GATE["A14 — Model Gateway<br/>Giảm định danh, timeout, giới hạn gọi"]
        OUT["A15 — Output Guard<br/>Phạm vi trả lời, căn cứ và citation"]
        CACHE["A16 — Knowledge Query Cache<br/>Exact L1; semantic L2; guard thực thể và NLI"]
        STORE["A11 — Persistence and Unit of Work"]
    end
    CHAT -->|"Kiểm tra nội dung và ngữ cảnh"| INPUT
    CHAT -->|"Nếu là triệu chứng: gửi dữ kiện và tin gốc"| OBS
    CHAT -->|"Sau safety/policy: chỉ whitelist kiến thức chung"| CACHE
    CACHE -->|"Exact lookup / ghi TTL"| L1
    CACHE -->|"Semantic Top-K, lưu đáp án chung và nguồn"| L2
    CACHE -->|"Duyệt/hiệu lực/phiên/hash nguồn hiện hành"| REG
    CACHE -->|"Re-check hit, không gọi LLM"| OUT
    CHAT -->|"MISS hoặc không đủ điều kiện cache: lấy bằng chứng"| RET
    RET -->|"Đọc kế hoạch được phép"| PLAN
    RET -->|"Xác minh phiên bản và nguồn được duyệt"| REG
    RET -->|"SQL / vector search; lọc nguồn"| VEC
    REG -->|"Đọc metadata nguồn"| STORE
    REG -->|"Đọc bản tài liệu theo phiên bản"| FILE
    CHAT -->|"Chỉ khi đủ căn cứ và trong phạm vi"| GATE
    GATE -->|"HTTPS: yêu cầu sinh nội dung"| AI
    CHAT -->|"Kiểm tra bản sinh với bằng chứng"| OUT
    CHAT -->|"Write-back chỉ bản sinh cô lập, nguồn còn hợp lệ"| CACHE
    CHAT -->|"Lưu câu trả lời, nguồn và trạng thái"| STORE
    STORE -->|"SQL"| DB
```

- A12 kiểm tra điều kiện whitelist sau safety/policy; không chạm cache cho RED/YELLOW/LOCK/BLOCK hoặc câu cá nhân/chưa rõ. A12 bảo toàn ngữ cảnh; câu hỏi “khi nào cần cấp cứu” hay câu phủ định không tự trở thành báo cáo đang có dấu hiệu đó. Khi thiếu dữ kiện, hỏi thêm; kết quả trích xuất AI là dữ liệu hỗ trợ, chưa phải xác nhận chuyên môn.
- A05/A06 giữ đường sàng lọc theo quy tắc trước bước sinh câu trả lời. Nhánh khẩn bỏ qua sinh nội dung tự do; hiển thị thông điệp đã duyệt. Không đợi gateway hoặc worker.
- A13 kết hợp nguồn kiến thức được duyệt và kế hoạch cá nhân đúng đợt/phiên bản. Kế hoạch là loại bằng chứng riêng, không bắt buộc tồn tại trong vector. Nguồn mâu thuẫn hoặc thiếu thì hỏi thêm/chuyển hỗ trợ, không tự suy đoán.
- A14 chỉ được gọi khi cần sinh câu trả lời; cache hit hợp lệ không gọi LLM. A14 tập trung cấu hình nhà cung cấp, model cho phép, timeout và giới hạn đầu vào. Công nghệ embedding/reranker cụ thể cần tương thích kho vector cũ; bộ C4 không thay model hoặc re-embed kho.
- A15 áp dụng cả cache hit và câu trả lời mới; không bỏ qua kiểm tra vì nội dung đã từng đạt. A15 kiểm tra nội dung có được nguồn hỗ trợ, giới hạn điều trị và trích dẫn. Có citation không tự chứng minh câu trả lời đúng. Đầu ra không đạt bị thay bằng phản hồi dự phòng.
- A09 lưu nguồn tại thời điểm trả lời, liên kết tin/phiếu/sự kiện cho bản tóm tắt; phân biệt nội dung AI với phần nhân viên đã kiểm tra. Tài liệu truy xuất là dữ liệu, không được ghi đè chỉ dẫn hệ thống hoặc cấp quyền gọi công cụ.

A16 theo [ADR-001](../decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md): L1 exact → L2 cùng intent/phiên bản, guard thực thể/lớp câu hỏi/phủ định và NLI hai chiều; vector câu hỏi được tái sử dụng cho A13 khi MISS nếu đúng model/phiên bản. A10 kiểm tra nguồn đã duyệt, hiệu lực, thu hồi và phien_duyet ở hit và trước trả lời/write-back. Bất kỳ kiểm tra nào không xác minh được đều không phục vụ cache; lỗi cache chỉ fallback RAG, không bypass quyền/nguồn. Cache không chứa hồ sơ, kế hoạch hoặc lịch sử người bệnh; write-back chỉ từ ngữ cảnh sinh cô lập. Hit vẫn đi A09 lưu tin/citation/audit. L2 là bảng mới; VECTOR cũ chỉ đọc.

## 4. Worker — component xử lý nền

```mermaid
flowchart TB
    DB[("Container ngoài phạm vi: DB / PostgreSQL")]
    L1[("Container: CACHE-L1")]
    L2[("Container: CACHE-L2")]
    subgraph WORK["Container: WORKER — Python"]
        DIS["W01 — Cron Scheduler<br/>Quét theo chu kỳ không dùng outbox; kích hoạt tác vụ đến hạn"]
        SCHED["W02 — Task Generator<br/>Phát hành hoặc thay nhiệm vụ bổ sung theo kế hoạch"]
        NOTIFY["W03 — Notification Delivery<br/>Phát hành thông báo trong ứng dụng và ghi trạng thái/retry trên notifications"]
        MISS["W04 — Non-response Monitor<br/>Kiểm tra check-in và quy tắc vận hành"]
        RETRY["W05 — Screening Recovery<br/>Phục hồi sàng lọc quá lease chưa hoàn thành"]
        INVALIDATE["W08 — Cache Cleanup<br/>Dọn bổ sung L1/L2 theo lịch và bản ghi hết hạn"]
        DOMAIN["W06 — Shared Domain Modules<br/>Dùng A02–A07, A10 và A16<br/>Chạy trong tiến trình worker"]
        STORE["W07 — Persistence and Unit of Work<br/>Dùng thư viện A11; giao dịch và chống trùng"]
    end
    DIS -->|"Nhiệm vụ chờ gia hạn/bổ sung"| SCHED
    DIS -->|"Đến hạn nhắc"| NOTIFY
    DIS -->|"Đến kỳ kiểm tra"| MISS
    DIS -->|"screening_jobs quá lease / lỗi"| RETRY
    SCHED -->|"Sinh nhiệm vụ theo phiên bản"| DOMAIN
    NOTIFY -->|"Đọc nguồn, quyền nhận, hủy và hiệu lực qua interface"| DOMAIN
    NOTIFY -->|"Cập nhật trạng thái phát hành/retry ngay trên notifications"| STORE
    DIS -->|"Quét dọn định kỳ"| INVALIDATE
    INVALIDATE -->|"Tra cache vô hiệu / hết hạn qua A10/A16"| DOMAIN
    INVALIDATE -->|"Xóa L1 sót/hết hạn"| L1
    INVALIDATE -->|"Dọn bản ghi L2 vô hiệu/hết hạn"| L2
    MISS -->|"Đọc lịch; tạo yêu cầu liên hệ nếu đủ điều kiện"| DOMAIN
    RETRY -->|"Gọi cùng bộ sàng lọc và tạo hồ sơ"| DOMAIN
    DOMAIN -->|"Ghi kết quả qua repository của module"| STORE
    STORE -->|"SQL / transaction"| DB
```

W06/W07 là code thư viện dùng chung với API nhưng được thực thi ngay trong worker; không phải kết nối giữa hai tiến trình. Module thông báo W03 sở hữu `notifications` và trực tiếp cập nhật `trang_thai_phat_hanh`, `so_lan_thu`, `loi_gan_nhat` trên bảng đó (bỏ `outbox_events`); A04 cung cấp truy vấn đọc trạng thái, không tự ghi kết quả gửi. Kênh MVP là trong ứng dụng; adapter nhà cung cấp ngoài sẽ bổ sung sau khi chốt kênh.

**Phạm vi đọc của W03:** nhiệm vụ/thuốc qua A04; kích hoạt/gia hạn/kết thúc qua A03; hồ sơ/nguồn qua A07; tài khoản/điều kiện nhận qua A02. W03 dùng danh tính hệ thống giới hạn bởi tác vụ, không quyền đọc toàn bộ hồ sơ. Kiểm tra lại `huy_luc` và nguồn còn hiệu lực trong giao dịch phát hành; không coi thông báo đã phát hành là đã đọc. W03 sở hữu `notifications`; A03/A04 yêu cầu hủy qua interface cùng Unit of Work, không viết thẳng bảng.

W08 chỉ đóng vai trò dọn định kỳ L1/L2 (vô hiệu chính thực hiện đồng bộ ngay trong API khi A10 đổi trạng thái nguồn); kiểm tra nguồn đồng bộ của A10/A16 chặn hit stale tức thì trước khi worker chạy. Redis lỗi hoặc worker chậm không làm nguồn thu hồi được phép sử dụng lại.

W04 chỉ dùng lịch check-in, phản hồi và trạng thái phát hành `notifications`; không suy nguy cơ lâm sàng từ mất phản hồi hoặc thiếu tick thuốc. W05 và API cùng nhận Lần sàng lọc qua khóa `screen:{loai_nguon}:{ma_nguon}:{lan_danh_gia}`, lease có phiên sở hữu; không chỉ kiểm tra rồi tạo theo hai đường độc lập. Phiên quy tắc/bản chụp chốt một lần; ghi kết quả thành công và khóa chuyển hỗ trợ trên `case_sources` unique → `care_cases` cùng giao dịch. Kết quả ghi từ lease cũ bị từ chối, tác vụ đã thành công được đọc lại. Lỗi trước chuẩn bị lưu trực tiếp vào `screening_jobs.loi_gan_nhat` và `so_lan_thu`; đánh giá lại chủ đích cấp lượt mới. Chi tiết [DB mục 9.1](../DATABASE_DESIGN.md#91-ràng-buộc-nghiệp-vụ-và-giao-dịch-chính); hợp nhất hai báo cáo khác nhau vẫn cần tiêu chí nghiệp vụ riêng.

## 5. Ràng buộc cần giữ khi triển khai

| Tình huống | Component chịu trách nhiệm | Bất biến |
|---|---|---|
| Thay kế hoạch | A03, A04, W02 | Giữ phiên bản cũ và kết quả quá khứ; thay nhiệm vụ tương lai có liên kết, không sinh hai lần dùng đang hiệu lực. |
| Tick bù | A04 | Gắn đúng nhiệm vụ của ngày trước; thời điểm ghi nhận khác thời điểm dùng thuốc. |
| Form và chat cùng báo triệu chứng | A05, A06, A09 | Dùng chung dữ kiện JSONB/sàng lọc; giữ nguồn tin; không bắt khai lại phần đã đủ. |
| Hai người nhận cùng việc | A07, A11 | Chỉ một giao dịch nhận cùng hồ sơ (`nguoi_xu_ly_id IS NULL`) thành công. |
| Bác sĩ tham gia đánh giá | A07, A03 | Đánh giá chuyên môn (`clinical_reviews`) không tự xóa trách nhiệm điều phối (`nguoi_xu_ly_id`) của điều dưỡng. |
| Kết thúc đợt | A03, A07, A11 | Kiểm tra lại việc mới phát sinh trong giao dịch; chỉ bác sĩ phụ trách đợt được phép quyết định. |
| Sàng lọc lỗi | A06, W05 | Trạng thái lỗi khác bình thường; giữ dữ liệu và thử lại cùng `khoa_tac_vu`; hướng dẫn khẩn không chờ xử lý nền. |
| AI hoặc vector lỗi | A09, A13–A15 | Phản hồi dự phòng; không tự tạo căn cứ; giữ luồng nghiệp vụ bằng form. |
| Retry sau lỗi | A04–A07, A11, W03, W05, W07 | Giữ `khoa_chong_trung` / `khoa_tac_vu`; không nhân đôi phiếu/nhiệm vụ/cảnh báo/thông báo. |

Chi tiết bảng và ràng buộc dữ liệu nằm trong [DATABASE_DESIGN.md](../DATABASE_DESIGN.md); diễn biến từng luồng nằm trong [DATA_FLOW.md](../DATA_FLOW.md). C3 xác định trách nhiệm module, không thay thế hai tài liệu đó.

## Ranh giới sau rút gọn 28 bảng

- **Chống trùng và thử lại trực tiếp trên bảng chính (bỏ `submission_requests` và `outbox_events`):** A04/A05 dùng `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung` trên `checkins`, `medication_reports`, `symptom_reports`; W03 dùng `trang_thai_phat_hanh`, `so_lan_thu`, `loi_gan_nhat` trên `notifications`; A06/W05 dùng lease + `so_lan_thu`/`loi_gan_nhat` trên `screening_jobs`.
- **Dữ liệu lai Quan hệ + JSONB (Pydantic schema):** A04 giữ `khung_gio jsonb`/`thu_trong_tuan jsonb` trên `item_schedules`; A05 giữ `answers jsonb`/`findings jsonb`; A09 giữ `source_refs jsonb` trên `ai_summaries`; A16 giữ `source_snapshot jsonb` trên `query_cache_entries`.
- **Hoãn ca trực & bàn giao (`A08` / `UC-SH-01`):** Bỏ `shifts`, `shift_members`, `handover_items`, `episode_clinicians`, `episode_decisions`, `case_assignments`, `followup_actions`; A03 lưu `ma_bac_si_phu_trach` và quyết định đợt ngay trên `care_episodes`, A07 lưu `nguoi_xu_ly_id` và hướng dẫn tiếp theo ngay trên `care_cases`.
- **Langfuse & Audit:** A09/A12–A16 dùng adapter Langfuse cho prompt/model, retrieval, guard, cache, latency/token và đánh giá chất lượng. A11 giữ `audit_events` nghiệp vụ tối thiểu; `ai_trace_id` tùy chọn trên tin/tóm tắt, lọc định danh trước xuất và không chặn nghiệp vụ nếu Langfuse lỗi.

Quản lý tái khám ngoài phạm vi. Tiếp nhận sau tái khám dùng A03 tạo đợt nháp mới cùng bệnh nhân và gắn bác sĩ phụ trách, sau đó bác sĩ lập/duyệt kế hoạch mới; việc mở của đợt cũ vẫn theo quy trình xử lý/kết thúc đợt.
