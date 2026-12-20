# Aftercare-AI — AI Agent hỗ trợ chăm sóc bệnh nhân hen sau xuất viện

Hệ thống hỗ trợ bệnh nhân **hen phế quản sau xuất viện** thực hiện kế hoạch do bác sĩ xác nhận, kết hợp **quản lý kế hoạch chăm sóc**, **sàng lọc theo quy tắc** và **AI Agent hỏi đáp có nguồn**. Bệnh nhân check-in, ghi nhận dùng thuốc và báo triệu chứng; đội ngũ nhân viên y tế tiếp nhận và theo dõi các trường hợp cần hỗ trợ.

> Trạng thái hiện tại: repo đã có form check-in, chatbot RAG, quản lý kế hoạch, nhắc nhở và xử lý cảnh báo ở các mức triển khai khác nhau. Bộ tài liệu trong `docs-rebuild` xác định yêu cầu cho bản xây lại; không phải mọi chức năng bên dưới đã hoàn thành. Bản đầu dùng dữ liệu mô phỏng, chưa dùng hồ sơ bệnh nhân thật.

> AI không chẩn đoán, kê đơn hoặc tự thay đổi điều trị. Quyết định chuyên môn thuộc bác sĩ; nội dung và quy tắc y tế cần được thẩm định trước khi sử dụng thực tế.

## Cấu trúc thư mục

| Thư mục | Nội dung |
|---|---|
| `backend/src/` | **Code backend đang chạy** (FastAPI), chia theo `modules/<module>/<lớp>`: `assistant` (đồ thị chat, guards, gateway LLM), `knowledge` (RAG, nạp tài liệu), `cache`, `care`, `cases`, `screening`, `observation`, `identity`, `notifications`; `workers/` là các job nền |
| `backend/tests/` | Test tự động: `modules/` (đơn vị), `integration/` (DB test thật), `eval/` (**script đánh giá**, kết quả trong `eval/results/`) |
| `backend/migrations/`, `backend/scripts/` | Migration Alembic; script seed dữ liệu mẫu |
| `frontend/` | Giao diện React (Vite): 4 cổng bệnh nhân / điều dưỡng / bác sĩ / quản trị; test giao diện Playwright trong `frontend/tests/` |
| `tests/eval/`, `tests/redteam/` | **Dữ liệu** đánh giá (holdout A12/Policy, ca E2E, Output Guard, red-team) mà script trong `backend/tests/eval/` đọc |
| `Data/` | Tài liệu nguồn (GINA 2023, QĐ 1851/BYT), chunk đã nhúng, golden dataset RAG, bộ câu cache |
| `pipeline/` | Pipeline nạp dữ liệu **ban đầu** (PDF → chunk → pgvector, xem `HOW_TO_RUN_AND_SEED_DB.md`); tài liệu tải lên sau này đi qua `backend/src/modules/knowledge/ingest/` |
| `scripts/` | Benchmark truy hồi RAG (IR) |
| `reports/` | **Báo cáo đánh giá.** Bắt đầu từ `reports/TONG_HOP_DANH_GIA.md` (tổng hợp mọi chỉ số); bản cũ đã bị thay thế nằm ở `reports/archive/` |
| `docs-rebuild/` | Tài liệu thiết kế hiện hành: phạm vi, chức năng, C4, cơ sở dữ liệu, ADR, design system, kịch bản demo |
| `docs/` | Tài liệu phụ: design handoff, kế hoạch, báo cáo cũ |
| `Evidence/` | Bằng chứng theo tuần (W04–W09) của quá trình làm; giữ nguyên để đối chiếu lịch sử |
| `infra/` | Cấu hình Langfuse (theo dõi trace LLM) |

## Cách chạy

**Chạy bằng Docker (một máy, 4 container: web, backend, db, redis).** Chi tiết và lưu ý: [`docs/DEPLOY.md`](docs/DEPLOY.md).

```bash
cp .env.prod.example .env.prod        # điền OPENROUTER_API_KEY, GEMINI_API_KEY, mật khẩu DB, JWT_SECRET
# lần đầu: đặt SEED_DEMO_DATA=true trong .env.prod để có tài khoản demo
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
curl http://localhost/health          # mở trình duyệt: http://localhost
```

**Chạy khi phát triển (backend, frontend chạy riêng, có hot reload):** xem [`HOW_TO_RUN_AND_SEED_DB.md`](HOW_TO_RUN_AND_SEED_DB.md).

**Phiên bản thư viện:** `requirements.txt` ghi yêu cầu tối thiểu; `requirements.lock` khoá phiên bản đã kiểm thử (Python 3.10.12), cài bằng `pip install -r requirements.txt -c requirements.lock`. Frontend khoá bằng `frontend/package-lock.json` (`npm ci`).

---

## 1. Phân tích đề bài Top-Down (Research)

Hệ thống được phân tích từ quy trình chăm sóc bệnh nhân hen tại nhà sau xuất viện:

- **Bối cảnh và vấn đề:** Bệnh nhân có thể khó thực hiện hướng dẫn, quên tái khám hoặc không biết khi nào cần liên hệ nhân viên y tế. Nhóm chăm sóc cần thông tin diễn biến và trách nhiệm xử lý rõ ràng khi có vấn đề.
- **Giải pháp Aftercare-AI:** Phối hợp các thành phần có ranh giới trách nhiệm riêng:
  1. **Kế hoạch chăm sóc:** Bác sĩ nhập thuốc đã kê, hướng dẫn chăm sóc, nội dung theo dõi và kế hoạch hành động; xác nhận trước khi kích hoạt.
  2. **Theo dõi và nhắc:** Hệ thống tạo nhiệm vụ từ kế hoạch, nhắc dùng thuốc và thu thập check-in theo lịch cùng báo triệu chứng chủ động.
  3. **Sàng lọc và chuyển xử lý:** Áp dụng quy tắc được duyệt, hiển thị hướng dẫn khẩn khi cần và chuyển thông tin tới đội điều dưỡng/bác sĩ.
  4. **AI Agent:** Hỗ trợ hiểu lời kể, hỏi thêm dữ kiện thiếu, trả lời dựa trên kế hoạch và tài liệu có nguồn, tóm tắt diễn biến cho nhân viên y tế.
  5. **Quản lý công việc chăm sóc:** Đội điều dưỡng chung nhận xử lý, ghi kết quả, chuyển bác sĩ phụ trách đánh giá và bác sĩ xác nhận kết thúc hoặc gia hạn.

### Phạm vi bệnh lý: Hen phế quản sau xuất viện

Bản đầu tập trung **một bệnh lý**, không mở rộng sang chăm sóc vết mổ hoặc các bệnh khác. Thời gian theo dõi và tần suất check-in lấy từ kế hoạch được bác sĩ xác nhận, không cố định mọi bệnh nhân phải theo dõi 14 ngày.

Các lựa chọn nghiệp vụ đã thống nhất:

- **Check-in bằng form:** Giữ cách nhập hiện tại, không bắt bệnh nhân chat trả lời từng câu. Chưa đo/chưa khai được phân biệt với chỉ số bình thường.
- **Báo triệu chứng bằng form hoặc chat:** Cùng một luồng xử lý, không bắt điền lại form khi đã cung cấp đủ thông tin qua chat.
- **Nhắc thuốc và tick bù:** Nhắc theo lịch độc lập với check-in. Thiếu tick chỉ là chưa xác nhận; cho xác nhận bù đúng lần dùng của ngày trước, không tự tạo cảnh báo bỏ thuốc.
- **Mất phản hồi:** Bỏ lỡ một check-in được nhắc tự động; kéo dài theo ngưỡng cần chốt thì tạo yêu cầu điều dưỡng liên hệ, không tự kết luận nguy cơ lâm sàng.
- **Một đội điều dưỡng chung & bác sĩ phụ trách theo đợt (MVP Đồ án 18 bảng):** Bỏ chia nhiều nhóm bệnh nhân/nhân viên; điều dưỡng thuộc một đội chung nhận xử lý hồ sơ độc quyền, bác sĩ phụ trách được gắn trực tiếp trên đợt theo dõi. Quản lý ca trực 24/7 và bàn giao ca (`UC-SH-01`) hoãn sang hướng phát triển sau đồ án.
- **Tái khám:** Bác sĩ phụ trách đặt, đổi hoặc hủy một lịch tái khám cho đợt (giờ, nơi khám, dặn dò); bệnh nhân thấy lịch ở trang tổng quan và được nhắc trước 3 ngày, 1 ngày, 2 giờ. Không xác nhận đi khám. Sau tái khám nếu cần theo dõi tiếp sẽ lập đợt chăm sóc mới và kế hoạch mới do bác sĩ duyệt.
- **Thuốc xịt và thuốc uống:** Mỗi thuốc trong kế hoạch có ngày bắt đầu và ngày kết thúc. Thuốc uống đợt ngắn (ví dụ Prednisolone sau cơn kịch phát) hết ngày kết thúc thì hệ thống ngừng nhắc.
- **Kết thúc theo dõi:** Bác sĩ xác nhận kết thúc hoặc gia hạn. Hết ngày dự kiến không tự đóng đợt; kết thúc theo dõi không đồng nghĩa ngừng thuốc.

Phạm vi tuổi, ngưỡng chuyên môn, thời hạn xử lý từng mức và ngưỡng vận hành cache còn cần chốt.

### Sơ đồ tư duy và cấu trúc sản phẩm (Product Mind Map)

```mermaid
flowchart TB
    ROOT["Aftercare-AI"]
    ROOT --> PLAN["Kế hoạch chăm sóc"]
    PLAN --> P1["Bác sĩ nhập và xác nhận"]
    PLAN --> P2["Phiên bản, kết thúc hoặc gia hạn"]
    ROOT --> PATIENT["Bệnh nhân tại nhà"]
    PATIENT --> P3["Xem kế hoạch và check-in"]
    PATIENT --> P4["Nhắc thuốc và tick bù"]
    PATIENT --> P5["Báo triệu chứng bằng form hoặc chat"]
    ROOT --> AI["AI và sàng lọc"]
    AI --> P6["Hỏi đáp có nguồn & Cache"]
    AI --> P7["Quy tắc cảnh báo và tóm tắt"]
    ROOT --> TEAM["Đội chăm sóc chung"]
    TEAM --> P8["Điều dưỡng tiếp nhận và liên hệ"]
    TEAM --> P9["Bác sĩ đánh giá và quyết định"]
    TEAM --> P10["Theo dõi mất phản hồi"]
    ROOT --> CONTROL["Quản trị và kiểm soát"]
    CONTROL --> P11["Tài khoản, quyền và nhật ký"]
    CONTROL --> P12["Nguồn dữ liệu, cache và bộ quy tắc"]
```

Chi tiết phạm vi, chức năng, luồng dữ liệu, thiết kế DB và kiến trúc C4:

- [01-SCOPE.md — Phạm vi](docs-rebuild/01-SCOPE.md)
- [02-FEATURES.md — Chức năng và hiện trạng](docs-rebuild/02-FEATURES.md)
- [03-USE_CASES.md — 9 Use cases MVP và BR](docs-rebuild/03-USE_CASES.md)
- [DATA_FLOW.md — Luồng dữ liệu](docs-rebuild/DATA_FLOW.md)
- [DATABASE_DESIGN.md — Thiết kế DB 18 bảng MVP](docs-rebuild/DATABASE_DESIGN.md)
- [Kiến trúc C4 (C1–C3)](docs-rebuild/C4Architecture/README.md) và [ADR-001 Query Caching](docs-rebuild/decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md)

Chatbot hiện có được giữ làm nền. Các điểm cần hoàn thiện gồm phân biệt câu hỏi kiến thức/phủ định với triệu chứng hiện tại, sử dụng kế hoạch cá nhân làm bằng chứng và liên kết báo cáo/cảnh báo với tin nhắn gốc. Đối chiếu code và giới hạn kiểm thử được ghi trong tài liệu chức năng.

---

## 2. Use Case Diagram và User Stories INVEST

### 2.1 Sơ đồ Use Case tổng thể (Use Case Diagram)

```mermaid
flowchart TB
    subgraph roles["Vai trò"]
        direction LR
        patient(["Bệnh nhân"])
        nurse(["Điều dưỡng"])
        doctor(["Bác sĩ"])
        admin(["Quản trị viên"])
    end

    subgraph system["Aftercare-AI — Ranh giới hệ thống mục tiêu"]
        direction LR
        patientCases["Bệnh nhân<br/><br/>UC-CI-01 Check-in<br/>UC-RM-01 Ghi nhận dùng thuốc<br/>UC-SY-01 Báo triệu chứng<br/>UC-QA-01 Hỏi đáp AI"]
        nurseCases["Điều dưỡng (Đội chung)<br/><br/>UC-AL-01 Xử lý cảnh báo<br/>UC-NR-01 Liên hệ khi mất phản hồi"]
        doctorCases["Bác sĩ phụ trách đợt<br/><br/>UC-CP-01 Lập và kích hoạt kế hoạch<br/>UC-DR-01 Đánh giá trường hợp được chuyển<br/>UC-EP-01 Kết thúc hoặc gia hạn"]
        adminCases["Quản trị viên<br/><br/>Tài khoản và quyền truy cập<br/>Use case quản trị chi tiết chưa đặc tả"]
    end

    patient --> patientCases
    nurse --> nurseCases
    doctor --> doctorCases
    admin --> adminCases

    classDef actor fill:#666,color:#fff,stroke:#333
    classDef primary fill:#1168bd,color:#fff,stroke:#0b4f9e
    classDef standard fill:#3a7bd5,color:#fff,stroke:#245fa8
    classDef adminStyle fill:#8a5a13,color:#fff,stroke:#68420d
    class patient,nurse,doctor,admin actor
    class patientCases primary
    class nurseCases,doctorCases standard
    class adminCases adminStyle
    style roles fill:#fff,stroke:#bbb,stroke-dasharray:5 5
    style system fill:#f8fbff,stroke:#1168bd,stroke-dasharray:5 5
```

**10 use case cốt lõi** (MVP đồ án 18 bảng) bao phủ từ kế hoạch xuất viện, lịch tái khám tới kết thúc đợt theo dõi (`UC-SH-01` bàn giao ca được đưa sang hướng phát triển sau đồ án; giữ nguyên ID các UC còn lại). Các tác vụ tự động như nhắc lịch và sàng lọc nằm trong luồng hệ thống; AI không phải một vai trò có quyền quyết định chuyên môn. Quản trị tài khoản và phê duyệt nguồn/quy tắc còn cần đặc tả chi tiết.

Luồng liên kết chính: **kế hoạch được xác nhận → nhiệm vụ theo dõi → dữ liệu bệnh nhân → sàng lọc → điều dưỡng xử lý → bác sĩ đánh giá khi cần → tiếp tục theo dõi hoặc kết thúc**. Hướng dẫn khẩn cho bệnh nhân không phụ thuộc việc điều dưỡng đã nhận cảnh báo.

Chi tiết luồng chính, ngoại lệ, hậu điều kiện, tiêu chí nghiệm thu và quy tắc nghiệp vụ: [03-USE_CASES.md](docs-rebuild/03-USE_CASES.md).

### 2.2 Danh mục User Stories và đối chiếu INVEST

Các story dưới đây diễn đạt lại **10 use case MVP** (`US-10`/`UC-SH-01` hoãn sang hướng phát triển), không mở rộng phạm vi. Đây là backlog ở mức nghiệp vụ; cần chia nhỏ và ước lượng trước triển khai, chưa khẳng định mọi story đã đạt đầy đủ INVEST.

| Story | Nội dung và giá trị | Use case |
|---|---|---|
| US-01 | Là bác sĩ, tôi muốn nhập và xác nhận kế hoạch để hệ thống theo dõi đúng chỉ định. | UC-CP-01 |
| US-02 | Là bệnh nhân, tôi muốn điền form check-in để ghi nhận diễn biến mà không phải trả lời chat từng câu. | UC-CI-01 |
| US-03 | Là bệnh nhân, tôi muốn được nhắc thuốc và tick bù đúng lần dùng để nhật ký phản ánh việc tôi đã thực hiện. | UC-RM-01 |
| US-04 | Là điều dưỡng, tôi muốn nhận yêu cầu liên hệ khi bệnh nhân mất phản hồi kéo dài để tìm nguyên nhân và hỗ trợ. | UC-NR-01 |
| US-05 | Là bệnh nhân, tôi muốn báo triệu chứng bằng form hoặc chat để được hướng dẫn và chuyển hỗ trợ khi cần. | UC-SY-01 |
| US-06 | Là bệnh nhân, tôi muốn hỏi về kế hoạch và chăm sóc hen, nhận câu trả lời có nguồn để hiểu việc cần làm. | UC-QA-01 |
| US-07 | Là điều dưỡng, tôi muốn nhận độc quyền, xử lý và theo dõi cảnh báo để mỗi trường hợp có trách nhiệm rõ ràng. | UC-AL-01 |
| US-08 | Là bác sĩ, tôi muốn xem diễn biến và ghi quyết định để xử lý trường hợp được chuyển lên. | UC-DR-01 |
| US-09 | Là bác sĩ, tôi muốn đặt lịch tái khám cho bệnh nhân và để hệ thống nhắc trước, để bệnh nhân không quên hẹn. | UC-FU-01 |
| US-11 | Là bác sĩ, tôi muốn rà soát diễn biến để quyết định kết thúc hoặc gia hạn đợt theo dõi. | UC-EP-01 |

| Tiêu chí | Áp dụng trong Aftercare-AI |
|---|---|
| **Independent (Độc lập)** | Mỗi story có mục tiêu riêng; phụ thuộc như kế hoạch đã kích hoạt và đội điều dưỡng chung được chỉ rõ, không coi mọi story triển khai độc lập hoàn toàn. |
| **Negotiable (Thương lượng)** | Cách bố trí giao diện và triển khai có thể điều chỉnh; giữ các quyết định đã chốt như check-in bằng form, tick bù và quyền quyết định của bác sĩ. |
| **Valuable (Có giá trị)** | Giúp bệnh nhân thực hiện kế hoạch hoặc giúp đội chăm sóc tiếp nhận, xử lý và chuyển trách nhiệm rõ ràng. |
| **Estimable (Ước lượng được)** | Có tác nhân, dữ liệu, luồng và ngoại lệ; cần chốt các ngưỡng và quyền còn mở trước khi ước lượng đầy đủ. |
| **Small (Vừa vặn)** | Danh mục hiện là các nhóm nghiệp vụ; kế hoạch và xử lý cảnh báo cần tách thành story nhỏ hơn khi lập kế hoạch triển khai. |
| **Testable (Kiểm thử được)** | Có tiêu chí quan sát được: không tạo trùng, thiếu tick không báo bỏ thuốc, một người nhận cảnh báo tại một thời điểm, chỉ bác sĩ xác nhận thay đổi điều trị/kết thúc. |

Tiêu chí nghiệm thu theo từng use case nằm trong [03-USE_CASES.md](docs-rebuild/03-USE_CASES.md); phụ thuộc chức năng nằm trong [02-FEATURES.md](docs-rebuild/02-FEATURES.md). Các điểm chưa chốt được tập hợp tại [01-SCOPE.md](docs-rebuild/01-SCOPE.md#các-điểm-cần-chốt-trước-triển-khai).

### 2.3 Phân quyền người dùng (Roles & Permissions)

| Quyền hạn / Khả năng | Bệnh nhân | Điều dưỡng | Bác sĩ | Quản trị viên |
|---|---|---|---|---|
| Xem kế hoạch và diễn biến | Của mình | Đội chăm sóc chung | Đợt mình phụ trách | Không mặc định |
| Check-in, báo triệu chứng, xác nhận thuốc | Của mình | Không khai thay trong use case hiện tại | Không khai thay trong use case hiện tại | Không |
| Hỏi chatbot về kế hoạch cá nhân | Của mình | Chat cho nhân viên chưa đặc tả | Chat cho nhân viên chưa đặc tả | Không mặc định |
| Lập, xác nhận hoặc thay đổi kế hoạch điều trị | Không | Không | Có (bác sĩ phụ trách đợt) | Không |
| Nhận và xử lý cảnh báo | Xem phản hồi liên quan mình | Có (danh sách chung, nhận độc quyền) | Trường hợp chuyển đánh giá (`CHO_BAC_SI`) | Không |
| Chuyển trường hợp cần bác sĩ | Không | Có | Theo quy trình đánh giá trên `care_cases` | Không |
| Kết thúc hoặc gia hạn đợt theo dõi | Không | Hỗ trợ rà soát | Có (bác sĩ phụ trách đợt) | Không |
| Đặt, đổi, hủy lịch tái khám | Xem lịch và nhận nhắc của mình | Xem | Có (bác sĩ phụ trách đợt) | Không |
| Quản lý tài khoản và cấp quyền | Không | Không | Không | Có |
| Duyệt nguồn tri thức và bộ quy tắc | Không | Chưa chốt người có quyền | Chưa chốt người có quyền | Chưa chốt người có quyền |

Đây là quyền **mục tiêu của bản xây lại (MVP 18 bảng)**, cần được kiểm tra ở backend theo từng bệnh nhân, vai trò và đợt theo dõi. Quản trị viên không mặc nhiên đọc toàn bộ hồ sơ/hội thoại. Ca trực 24/7 và bàn giao ca (`UC-SH-01`) thuộc hướng phát triển sau đồ án.

Bộ tài liệu thiết kế trong `docs-rebuild` hiện đã hoàn chỉnh ở mức phạm vi, chức năng, 10 use case, [luồng dữ liệu](docs-rebuild/DATA_FLOW.md), [thiết kế cơ sở dữ liệu 18 bảng](docs-rebuild/DATABASE_DESIGN.md), [kiến trúc C4 (C1–C3)](docs-rebuild/C4Architecture/README.md) [ADR-001](docs-rebuild/decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md) và [ADR-002](docs-rebuild/decisions/ADR-002-AGENTIC-PLAN-CACHING.md). Đặc tả UI/UX, API chi tiết và triển khai DDL/code sẽ thực hiện sau khi chốt các điểm nghiệp vụ còn mở.
