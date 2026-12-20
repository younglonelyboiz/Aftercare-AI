# Thiết kế cơ sở dữ liệu Aftercare AI — Bản MVP Đồ án (18 bảng)

Ngày 03/12/2026. **Bản thiết kế để triển khai đồ án; chưa tạo bảng vật lý.** PostgreSQL + `pgvector`. Dữ liệu nghiệp vụ cũ không chuyển; kho vector cũ giữ nguyên. Xem [luồng dữ liệu](DATA_FLOW.md), [use case](03-USE_CASES.md), [C4](C4Architecture/README.md).

## 0. Định hướng: DB gọn, trọng tâm AI

Đồ án tập trung vào **AI an toàn cho chăm sóc sau xuất viện**: RAG có trích dẫn, guardrails, trích xuất triệu chứng từ hội thoại, sàng lọc theo quy tắc, Two-Layer Query Cache ([ADR-001](decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md)) và Agentic Plan Cache ([ADR-002](decisions/ADR-002-AGENTIC-PLAN-CACHING.md)). Phần nghiệp vụ chỉ giữ mức đủ để AI có ngữ cảnh và để demo đủ 10 use case.

| Nhóm | Bảng | Số |
|---|---|---|
| Nghiệp vụ tối thiểu | `users`, `patients`, `care_episodes`, `care_plans`, `observations`, `medication_logs`, `screening_results`, `care_cases`, `care_events` | 9 |
| AI và tri thức | `chat_conversations`, `chat_messages`, `knowledge_documents`, `knowledge_chunk_links`, `medical_knowledge_chunks` (cũ), `query_cache_entries`, `agent_plan_templates`, `ai_summaries`, `notifications` | 9 |

Tổng **18 bảng** (17 mới + 1 vector cũ). **Nguyên tắc rút gọn so với bản 28 bảng (29/11/2026):**

- Kế hoạch lưu một bản ghi có phiên bản, nội dung (thuốc, lịch, chỉ số nền, hướng dẫn) trong `noi_dung jsonb` kiểm định Pydantic. Bỏ `plan_items`, `medication_details`, `item_schedules`.
- Không sinh trước từng nhiệm vụ (`task_occurrences`). Nhắc và kiểm tra mất phản hồi tính lúc chạy từ lịch trong kế hoạch đang hiệu lực; mỗi lần dùng thuốc được định danh bằng `(med_key, ngay, gio)`.
- Phiếu định kỳ và báo triệu chứng gộp vào `observations` (`loai`), form và chat dùng chung một bảng và một bộ sàng lọc.
- Sàng lọc chạy đồng bộ, lưu `screening_results`. Bỏ lease/W05; worker chỉ quét quan sát chưa có kết quả để chạy bù. Bộ quy tắc nằm trong file YAML có version (`rule_version`), không lưu trong DB.
- `care_cases` gộp nguồn hồ sơ và quyết định bác sĩ. `care_events` là nhật ký chỉ thêm cho cả đợt và hồ sơ, thay `case_events` + `audit_events`. Trace AI ở Langfuse.
- Trích dẫn lưu snapshot trong `chat_messages.citations jsonb`, bỏ `message_citations`.

Các bảo đảm bị bỏ (lease, khóa lạc quan, audit tổng quát, chuỗi thay thế nhiệm vụ, quy tắc phiên bản hóa trong DB) được ghi ở **mục 8 — Hướng phát triển**.

## 1. Quy ước

- `PK` khóa chính; `FK` khóa ngoại; `UK` duy nhất; `?` có thể NULL.
- Thời điểm `timestamptz` lưu UTC, hiển thị `Asia/Ho_Chi_Minh`. Giờ trong lịch là giờ địa phương `HH:MM` kèm múi giờ của kế hoạch.
- Mọi cột `jsonb` được kiểm định bằng Pydantic schema trước khi ghi. Dữ liệu thiếu (`chua_do`, `khong_co_thiet_bi`, `chua_tra_loi`) luôn tách biệt với `0`/`false`.
- Cột "đúng một trong nhiều FK" có `CHECK (num_nonnulls(...) = 1)`.
- Mọi bảng có `tao_luc timestamptz NOT NULL DEFAULT now()`; sơ đồ lược bớt cột này.

## 2. Nghiệp vụ tối thiểu (9 bảng)

```mermaid
erDiagram
    users |o--o| patients : "ma_tai_khoan"
    patients ||--o{ care_episodes : "ma_benh_nhan"
    users ||--o{ care_episodes : "ma_bac_si_phu_trach"
    care_episodes ||--o{ care_plans : "ma_dot"
    care_episodes ||--o{ observations : "ma_dot"
    care_plans |o--o{ observations : "ma_ke_hoach"
    observations |o--o| observations : "ma_ban_truoc"
    care_episodes ||--o{ medication_logs : "ma_dot"
    observations |o--o{ medication_logs : "ma_observation"
    observations ||--o{ screening_results : "ma_observation"
    care_episodes ||--o{ care_cases : "ma_dot"
    screening_results |o--o{ care_cases : "ma_sang_loc"
    users |o--o{ care_cases : "nguoi_xu_ly_id"
    care_plans |o--o{ care_cases : "ma_ke_hoach_moi"
    care_episodes ||--o{ care_events : "ma_dot"
    care_cases |o--o{ care_events : "ma_ho_so"

    users {
        uuid ma PK
        varchar ten_dang_nhap UK
        text mat_khau_bam
        varchar ten_hien_thi
        varchar vai_tro
        jsonb quyen_bo_sung
        boolean dang_hoat_dong
    }
    patients {
        uuid ma PK
        uuid ma_tai_khoan FK,UK "có thể trống"
        varchar ma_benh_nhan UK
        varchar ho_ten
        date ngay_sinh "có thể trống"
        varchar so_dien_thoai "có thể trống"
    }
    care_episodes {
        uuid ma PK
        uuid ma_benh_nhan FK
        uuid ma_bac_si_phu_trach FK
        uuid nguoi_tao FK
        varchar ly_do_bat_dau
        varchar trang_thai
        timestamptz bat_dau_luc "có thể trống"
        date ket_thuc_du_kien "có thể trống"
        timestamptz ket_thuc_luc "có thể trống"
        timestamptz tai_kham_luc "có thể trống"
        text noi_tai_kham "có thể trống"
        text ghi_chu_tai_kham "có thể trống"
    }
    care_plans {
        uuid ma PK
        uuid ma_dot FK
        int phien_ban
        varchar trang_thai
        jsonb noi_dung
        uuid nguoi_tao FK
        uuid bac_si_duyet FK "có thể trống"
        timestamptz duyet_luc "có thể trống"
        text ly_do_thay_doi "có thể trống"
    }
    observations {
        uuid ma PK
        uuid ma_dot FK
        uuid ma_ke_hoach FK "có thể trống"
        uuid nguoi_gui FK
        varchar loai
        varchar nguon
        jsonb du_lieu
        text loi_ke_goc "có thể trống"
        uuid ma_tin_nhan_goc FK "có thể trống"
        uuid ma_ban_truoc FK "có thể trống"
        date ngay_lich "có thể trống"
        timestamptz quan_sat_luc "có thể trống"
        varchar khoa_chong_trung
        varchar ma_bam_noi_dung
    }
    medication_logs {
        uuid ma PK
        uuid ma_dot FK
        uuid ma_ke_hoach FK
        uuid nguoi_gui FK
        varchar med_key
        varchar cach_dung
        date ngay_du_kien "có thể trống"
        varchar gio_du_kien "có thể trống"
        timestamptz dung_thuc_te_luc "có thể trống"
        uuid ma_observation FK "có thể trống"
        varchar khoa_chong_trung
        varchar ma_bam_noi_dung
    }
    screening_results {
        uuid ma PK
        uuid ma_observation FK
        int lan_danh_gia
        varchar rule_version
        varchar ket_qua
        jsonb ly_do
        text huong_dan_khan "có thể trống"
    }
    care_cases {
        uuid ma PK
        uuid ma_dot FK
        varchar loai_viec
        varchar uu_tien
        varchar trang_thai
        varchar khoa_chuyen_ho_tro UK
        uuid ma_sang_loc FK "có thể trống"
        uuid ma_tin_nhan FK "có thể trống"
        uuid nguoi_xu_ly_id FK "có thể trống"
        timestamptz nhan_luc "có thể trống"
        text huong_dan_tiep_theo "có thể trống"
        date han_hoan_tat "có thể trống"
        text quyet_dinh_bac_si "có thể trống"
        timestamptz bac_si_quyet_dinh_luc "có thể trống"
        uuid ma_ke_hoach_moi FK "có thể trống"
        text ket_qua_dong "có thể trống"
        timestamptz dong_luc "có thể trống"
    }
    care_events {
        uuid ma PK
        uuid ma_dot FK
        uuid ma_ho_so FK "có thể trống"
        uuid nguoi_thuc_hien FK "có thể trống"
        varchar loai_tac_nhan
        varchar loai_su_kien
        jsonb chi_tiet
        text ly_do "có thể trống"
        timestamptz xay_ra_luc
    }
```

### Từ điển dữ liệu

| Bảng | Quy tắc |
|---|---|
| **Tài khoản** (`users`) | `vai_tro`: `benh_nhan` / `dieu_duong` / `bac_si` / `quan_tri_vien`. `quyen_bo_sung` là mảng quyền cấp riêng, MVP gồm `tiep_nhan` (tạo đợt) và `duyet_nguon` (duyệt tài liệu RAG); mặc định `[]`. Không lưu mật khẩu thô. Admin không mặc nhiên đọc hồ sơ y tế. Phiên đăng nhập dùng JWT ngắn hạn; khóa tài khoản có hiệu lực khi token hết hạn. |
| **Bệnh nhân** (`patients`) | Hồ sơ mô phỏng có thể tạo trước khi liên kết tài khoản; tài khoản liên kết phải có vai trò `benh_nhan`. |
| **Đợt theo dõi** (`care_episodes`) | `trang_thai`: `nhap` → `dang_theo_doi` → `da_ket_thuc`. `ly_do_bat_dau`: `SAU_XUAT_VIEN` / `SAU_TAI_KHAM`. `ma_bac_si_phu_trach` phải là `bac_si`. **Partial unique:** tối đa một đợt chưa kết thúc cho mỗi bệnh nhân (`WHERE trang_thai <> 'da_ket_thuc'`). Gia hạn, kết thúc, đổi bác sĩ đều ghi `care_events`. Hết `ket_thuc_du_kien` không tự đóng đợt. **Lịch tái khám** (`UC-FU-01`, migration `0004`): `tai_kham_luc`, `noi_tai_kham`, `ghi_chu_tai_kham` giữ một lịch hẹn sắp tới; không tách bảng vì mỗi đợt chỉ cần một lịch. Đặt/đổi ghi `care_events(DAT_LICH_TAI_KHAM)`, hủy ghi `HUY_LICH_TAI_KHAM`. `ket_thuc_du_kien` là ngày dự kiến kết thúc theo dõi, không phải ngày tái khám. |
| **Kế hoạch** (`care_plans`) | Duy nhất `(ma_dot, phien_ban)`. `trang_thai`: `nhap` → `da_duyet` → `da_thay_the`. **Partial unique:** tối đa một bản `da_duyet` mỗi đợt. Bản đã duyệt bất biến; thay đổi tạo bản mới và chuyển bản cũ sang `da_thay_the` trong cùng giao dịch. Chỉ bác sĩ phụ trách đợt được duyệt. `noi_dung` theo schema ở mục 2.1. |
| **Quan sát** (`observations`) | `loai`: `checkin` / `symptom`. `nguon`: `form` / `chat`. `ma_ke_hoach` có thể NULL để bệnh nhân **vẫn báo triệu chứng được khi đợt chưa có kế hoạch duyệt**. `du_lieu` theo schema mục 2.2. Báo qua chat bắt buộc `ma_tin_nhan_goc`; `du_lieu` ghi rõ trường nào do `benh_nhan_khai` hay `ai_trich_xuat`. Bổ sung khi làm rõ tạo bản mới trỏ `ma_ban_truoc`, không ghi đè bản đã sàng lọc. `ngay_lich` gắn phiếu check-in với ngày theo lịch (dùng cho mất phản hồi). Duy nhất `(nguoi_gui, khoa_chong_trung)`: cùng khóa + cùng hash trả bản cũ, khác hash báo xung đột. |
| **Ghi nhận thuốc** (`medication_logs`) | `med_key` trỏ thuốc trong `care_plans.noi_dung`. `cach_dung = theo_lich` bắt buộc `ngay_du_kien` + `gio_du_kien`; `khi_can` thì để trống hai cột này. **Partial unique** `(ma_dot, med_key, ngay_du_kien, gio_du_kien) WHERE cach_dung = 'theo_lich'`: một lần dùng chỉ một ghi nhận, nên tick bù ngày trước vẫn gắn đúng lần. Sửa ghi nhận là cập nhật bản ghi và ghi `care_events`. Tick kèm phiếu: cùng giao dịch với `observations`, gắn `ma_observation`. Thiếu tick chỉ là chưa xác nhận. |
| **Kết quả sàng lọc** (`screening_results`) | Duy nhất `(ma_observation, lan_danh_gia)`, lần đầu là 0. `ket_qua`: `XANH` / `VANG` / `DO` / `CHUA_DU_DU_LIEU`. `ly_do` lưu các quy tắc đã khớp và giá trị đầu vào đã dùng (đủ để giải thích). `rule_version` là version của file quy tắc YAML. Không có bản ghi nghĩa là chưa sàng lọc xong; worker W03 chạy bù. LLM không quyết định `ket_qua`. |
| **Hồ sơ xử lý** (`care_cases`) | `loai_viec`: `canh_bao` / `yeu_cau_lien_he` / `ho_tro_cham_soc`. `trang_thai`: `CHO_NHAN` → `DANG_XU_LY` ↔ `CHO_BAC_SI` → `HOAN_TAT`; `DANG_XU_LY` → `CHO_NHAN` khi trả việc; `DA_HUY` khi mở nhầm. `khoa_chuyen_ho_tro` UK chống tạo trùng khi retry: `screen:{ma_sang_loc}`, `nr:{ma_dot}:{ngay}`, `chat:{ma_tin_nhan}` (dùng cho cả hồ sơ mở do chính sách `POL-SELFHARM`, `POL-MED-STOP`). Tối đa một trong `ma_sang_loc` / `ma_tin_nhan` (mất phản hồi để trống cả hai). Nhận việc: `UPDATE ... SET nguoi_xu_ly_id = :me WHERE ma = :id AND trang_thai = 'CHO_NHAN' AND nguoi_xu_ly_id IS NULL`, chỉ một người thành công. Bác sĩ quyết định ghi `quyet_dinh_bac_si`; đính chính ghi đè và lưu bản cũ trong `care_events`. `ma_ke_hoach_moi` phải cùng đợt. Đóng cần `ket_qua_dong`. |
| **Nhật ký** (`care_events`) | Chỉ thêm. `loai_tac_nhan`: `nguoi_dung` / `he_thong`. `loai_su_kien` ví dụ: `TAO_DOT`, `DUYET_KE_HOACH`, `GIA_HAN`, `KET_THUC_DOT`, `DOI_BAC_SI`, `DAT_LICH_TAI_KHAM`, `HUY_LICH_TAI_KHAM`, `NHAN_VIEC`, `TRA_VIEC`, `CHUYEN_BAC_SI`, `BAC_SI_QUYET_DINH`, `DONG_HO_SO`, `SUA_GHI_NHAN_THUOC`, `TU_CHOI_QUYEN`. `chi_tiet` lưu trạng thái trước/sau và dữ liệu liên quan. |

### 2.1. Schema `care_plans.noi_dung`

```json
{
  "mui_gio": "Asia/Ho_Chi_Minh",
  "chi_so_nen": {"pef": 420, "spo2": null, "nguon": "giay_ra_vien", "xac_nhan_luc": "..."},
  "thuoc": [
    {"med_key": "symbicort", "ten": "Budesonide/Formoterol", "lieu": "2 nhát",
     "cach_dung": "theo_lich", "gio": ["08:00", "20:00"],
     "tu_ngay": "2026-12-01", "den_ngay": null},
    {"med_key": "prednisolone", "ten": "Prednisolone 5mg", "lieu": "8 viên uống",
     "cach_dung": "theo_lich", "gio": ["08:00"],
     "tu_ngay": "2026-12-01", "den_ngay": "2026-12-05"},
    {"med_key": "ventolin", "ten": "Salbutamol", "lieu": "2 nhát",
     "cach_dung": "khi_can", "dieu_kien": "Khó thở, khò khè"}
  ],
  "theo_doi": {"gio": "19:00", "moi_n_ngay": 1, "nguong_mat_phan_hoi_ngay": 2},
  "nguong": {"pef_do_pct": 60, "spo2_do": 90},
  "huong_dan_hanh_dong": {"xanh": "...", "vang": "...", "do": "..."},
  "huong_dan_khac": ["Tránh khói thuốc", "..."]
}
```

`med_key` giữ nguyên qua các phiên bản để log thuốc cũ vẫn gắn được. `tu_ngay`/`den_ngay` áp dụng cho cả thuốc xịt và thuốc uống; `den_ngay = null` nghĩa là theo đợt (đến khi đợt kết thúc), `den_ngay < tu_ngay` bị từ chối. Ngoài khoảng này W01 không nhắc và API không nhận ghi liều. Thuốc uống đợt ngắn như Prednisolone sau cơn kịch phát dùng `den_ngay`. Khi có ngày, kế hoạch đưa cho chatbot thêm một câu riêng, ví dụ "Thuốc Prednisolone 5mg dùng từ ngày 01/12/2026 đến hết ngày 05/12/2026." Thiếu chỉ số nền để `null`, không mặc định 500/98. `nguong` (tùy chọn) là ngưỡng sàng lọc riêng do bác sĩ ghi, ghi đè mặc định trong [screening/asthma_v1.yaml](screening/asthma_v1.yaml) mục `params`, chỉ nhận giá trị trong khoảng `cho_phep`. `huong_dan_hanh_dong` theo ba vùng, dùng để điền `{huong_dan_vung}` trong thông điệp sàng lọc.

### 2.2. Schema `observations.du_lieu`

```json
{
  "pef":              {"trang_thai": "co_du_lieu", "gia_tri": 310, "nguon": "benh_nhan_khai"},
  "spo2":             {"trang_thai": "khong_co_thiet_bi"},
  "kho_tho":          {"trang_thai": "co_du_lieu", "gia_tri": "khi_gang_suc", "nguon": "ai_trich_xuat"},
  "kho_khe":          {"trang_thai": "co_du_lieu", "gia_tri": true, "nguon": "ai_trich_xuat"},
  "thuc_giac_dem":    {"trang_thai": "chua_tra_loi"},
  "hoat_dong":        {"trang_thai": "co_du_lieu", "gia_tri": "han_che_mot_phan", "nguon": "benh_nhan_khai"},
  "so_nhat_cat_con":  {"trang_thai": "co_du_lieu", "gia_tri": 4, "nguon": "benh_nhan_khai"}
}
```

Checkin và symptom dùng cùng tập trường hen, nên một bộ quy tắc sàng lọc áp dụng được cho cả form lẫn chat. Danh sách trường đầy đủ, kiểu và giá trị hợp lệ lấy theo `fields` trong [screening/asthma_v1.yaml](screening/asthma_v1.yaml); đó là nguồn chuẩn cho schema Pydantic của `du_lieu`.

## 3. AI và tri thức (9 bảng)

```mermaid
erDiagram
    patients ||--o{ chat_conversations : "ma_benh_nhan"
    care_episodes |o--o{ chat_conversations : "ma_dot"
    chat_conversations ||--o{ chat_messages : "ma_hoi_thoai"
    knowledge_documents ||--o{ knowledge_chunk_links : "ma_tai_lieu"
    medical_knowledge_chunks ||--o{ knowledge_chunk_links : "chunk_id"
    care_episodes ||--o{ ai_summaries : "ma_dot"
    care_cases |o--o{ ai_summaries : "ma_ho_so"
    users ||--o{ notifications : "nguoi_nhan"

    chat_conversations {
        uuid ma PK
        uuid ma_benh_nhan FK
        uuid ma_dot FK "có thể trống"
        varchar tieu_de
    }
    chat_messages {
        uuid ma PK
        uuid ma_hoi_thoai FK
        int thu_tu
        varchar vai_tro_nguoi_gui
        text noi_dung
        varchar intent "có thể trống"
        varchar trang_thai_an_toan
        varchar cache_layer "có thể trống"
        varchar plan_cache "có thể trống"
        jsonb citations
        jsonb guard_result "có thể trống"
        int do_tre_ms "có thể trống"
        uuid ma_ke_hoach_ngu_canh FK "có thể trống"
        varchar ai_trace_id "có thể trống"
    }
    knowledge_documents {
        uuid ma PK
        varchar khoa_tai_lieu
        varchar nhan_phien_ban
        text dia_chi_nguon "có thể trống"
        varchar ma_bam_noi_dung "có thể trống"
        varchar trang_thai
        int phien_duyet
        uuid nguoi_duyet FK "có thể trống"
        timestamptz duyet_luc "có thể trống"
    }
    medical_knowledge_chunks {
        int id PK
        varchar chunk_id UK
        text content
        vector embedding
        jsonb metadata "có thể trống"
    }
    knowledge_chunk_links {
        uuid ma PK
        uuid ma_tai_lieu FK
        varchar chunk_id FK
        varchar ma_bam_luc_lien_ket
    }
    query_cache_entries {
        uuid ma PK
        varchar khoa_exact UK
        text cau_hoi_chuan_hoa
        vector embedding
        varchar intent
        varchar ngon_ngu
        text cau_tra_loi
        jsonb source_snapshot
        jsonb versions
        int so_lan_hit
        timestamptz het_han_luc
        timestamptz vo_hieu_luc "có thể trống"
    }
    agent_plan_templates {
        uuid ma PK
        varchar khoa_plan UK
        varchar intent
        jsonb task_keywords
        vector embedding
        jsonb plan_template
        jsonb versions
        int so_lan_dung
        int so_lan_thanh_cong
        timestamptz het_han_luc
        timestamptz vo_hieu_luc "có thể trống"
    }
    ai_summaries {
        uuid ma PK
        uuid ma_dot FK
        uuid ma_ho_so FK "có thể trống"
        varchar muc_dich
        text noi_dung_ai
        jsonb source_refs
        uuid nguoi_kiem_tra FK "có thể trống"
        text noi_dung_da_kiem_tra "có thể trống"
        varchar ai_trace_id "có thể trống"
    }
    notifications {
        uuid ma PK
        uuid nguoi_nhan FK
        uuid ma_dot FK "có thể trống"
        uuid ma_ho_so FK "có thể trống"
        varchar loai
        text noi_dung
        timestamptz du_kien_gui
        varchar khoa_chong_trung UK
        varchar trang_thai
        timestamptz da_doc_luc "có thể trống"
    }
```

### Từ điển dữ liệu

| Bảng | Quy tắc |
|---|---|
| **Hội thoại** (`chat_conversations`) | Của bệnh nhân với chatbot; `ma_dot` gắn đợt đang theo dõi lúc mở (NULL nếu chưa có), giúp tóm tắt theo đợt. |
| **Tin nhắn** (`chat_messages`) | Duy nhất `(ma_hoi_thoai, thu_tu)`. `vai_tro_nguoi_gui`: `benh_nhan` / `tro_ly`. `intent` (A12): `kien_thuc_chung` / `ca_nhan_ke_hoach` / `bao_trieu_chung` / `khan_cap` / `ngoai_pham_vi`. `trang_thai_an_toan`: `DUOC_PHEP` / `CAN_LAM_RO` / `BI_CHAN` / `LOI_KIEM_TRA` (không phải kết luận lâm sàng). `cache_layer`: `L1` / `L2` / `MISS` / `BO_QUA`. `plan_cache` (ADR-002): `HIT` / `MISS` / `BO_QUA`. `citations` là mảng snapshot `[{loai: "tai_lieu"|"ke_hoach", chunk_id?, ma_tai_lieu?, phien_duyet?, ma_ke_hoach?, trich_doan, ma_bam}]`, nên nguồn đổi sau này không làm sai câu trả lời cũ. `guard_result` lưu kết quả Input/Output Guard, gồm `policy_hits` (`[{rule_id, action}]`, ví dụ `POL-MED-STOP`) và phiên bản `input_policies.yaml`; có vi phạm `BLOCK` thì `trang_thai_an_toan = BI_CHAN`. `intent`, `cache_layer`, `plan_cache`, `do_tre_ms`, `guard_result` là **số liệu đánh giá AI** cho báo cáo. |
| **Tài liệu tri thức** (`knowledge_documents`) | Duy nhất `(khoa_tai_lieu, nhan_phien_ban)`. `trang_thai`: `NHAP` → `DA_DUYET` → `THU_HOI` / `HET_HIEU_LUC`. Người duyệt cần quyền `duyet_nguon`. Mỗi lần đổi trạng thái tăng `phien_duyet` và vô hiệu cache phụ thuộc (mục 4). |
| **Đoạn tri thức cũ** (`medical_knowledge_chunks`) | Bảng có sẵn, giữ nguyên cấu trúc, dữ liệu, embedding 1024 chiều. Chỉ đọc. |
| **Liên kết đoạn** (`knowledge_chunk_links`) | Duy nhất `(ma_tai_lieu, chunk_id)`. Chỉ đoạn thuộc tài liệu `DA_DUYET` mới được RAG và cache dùng. |
| **Cache kiến thức chung** (`query_cache_entries`) | L2 theo ADR-001. `versions` = `{guard, prompt, whitelist, embedding, nli}`; `khoa_exact` = hash(câu chuẩn hóa + intent + ngôn ngữ + `versions`), nên đổi phiên bản prompt không trùng khóa với mục cũ. `embedding vector(1024)` có index **HNSW** (`vector_cosine_ops`). `source_snapshot` = `[{chunk_id, ma_tai_lieu, phien_duyet, content_hash}]`, GIN `jsonb_path_ops`. Chỉ lưu câu trả lời kiến thức chung sinh trong ngữ cảnh cô lập (không hồ sơ/kế hoạch/lịch sử). Hit hợp lệ khi `vo_hieu_luc IS NULL`, `het_han_luc > now()`, mọi tài liệu trong snapshot còn `DA_DUYET` đúng `phien_duyet`, và Output Guard đạt lại. |
| **Mẫu kế hoạch agent** (`agent_plan_templates`) | Theo [ADR-002](decisions/ADR-002-AGENTIC-PLAN-CACHING.md). `khoa_plan` = hash(intent + `task_keywords` chuẩn hóa + `versions`); `versions` = `{tool_registry, planner_prompt, template_schema}`. `embedding vector(1024)` của `task_keywords` (HNSW) cho tra gần đúng cùng intent. `plan_template` = `{steps: [{tool, args}], slots}`; mọi tham số là placeholder `{ctx.*}`/`{slot.*}`, **không chứa dữ liệu bệnh nhân** (validator bắt buộc trước khi ghi), mọi `tool` thuộc allowlist. Chỉ cho intent `kien_thuc_chung` / `ca_nhan_ke_hoach`. Tỉ lệ `so_lan_thanh_cong / so_lan_dung` dưới ngưỡng thì đặt `vo_hieu_luc`. |
| **Tóm tắt AI** (`ai_summaries`) | `muc_dich`: `tom_tat_ho_so` / `tom_tat_dot`. `source_refs` = `[{type, id}]` các quan sát, tin nhắn, kết quả sàng lọc, sự kiện đã dùng. Tách `noi_dung_ai` và `noi_dung_da_kiem_tra`; tóm tắt không phải nguồn sự thật. |
| **Thông báo** (`notifications`) | MVP chỉ trong ứng dụng. `loai`: `nhac_thuoc` / `nhac_theo_doi` / `nhac_tai_kham` / `ho_so_moi` / `ket_thuc_dot` / `tin_nhan_moi`. `khoa_chong_trung` ví dụ `nhac:{ma_dot}:{med_key}:{ngay}:{gio}`, `taikham:{ma_dot}:{tai_kham_luc}:{3d|1d|2h}`; trùng khóa thì không tạo thêm. Đổi/hủy lịch tái khám xóa các nhắc `taikham:{ma_dot}:` còn `CHO_GUI` (bệnh nhân chưa thấy) để đổi về lịch cũ vẫn sinh lại được nhắc. `trang_thai`: `CHO_GUI` → `DA_GUI` / `DA_HUY`. `da_doc_luc` chỉ ghi khi người nhận mở. |

## 4. Ràng buộc và giao dịch chính

1. **Tạo đợt:** người có quyền `tiep_nhan` tạo `care_episodes` (`nhap`) + `care_events(TAO_DOT)` trong một giao dịch.
2. **Duyệt kế hoạch:** bác sĩ phụ trách duyệt `care_plans` → bản cũ `da_thay_the` + đợt `dang_theo_doi` + `care_events(DUYET_KE_HOACH)` trong một giao dịch. Nhắc tương lai tự đọc bản mới; thông báo `CHO_GUI` của bản cũ chuyển `DA_HUY`.
3. **Gửi phiếu kèm tick thuốc:** `observations` + các `medication_logs` trong một giao dịch; lỗi một mục thì rollback toàn bộ. Sau commit, API chạy sàng lọc ngay.
4. **Sàng lọc và mở hồ sơ:** ghi `screening_results` và (nếu cần) `care_cases` với `khoa_chuyen_ho_tro` trong một giao dịch, `INSERT ... ON CONFLICT DO NOTHING`. Hướng dẫn khẩn hiển thị ngay theo quy tắc, không chờ DB hay LLM. Nếu giao dịch lỗi, quan sát đã lưu vẫn còn và W03 chạy bù; UI báo "chưa xác nhận chuyển".
5. **Kết thúc đợt:** chỉ bác sĩ phụ trách; trong giao dịch kiểm tra không còn `care_cases` mở (hoặc đóng chúng với `ket_qua_dong`), hủy `notifications` `CHO_GUI`, ghi `care_events(KET_THUC_DOT)`. Kết thúc theo dõi không đồng nghĩa dừng thuốc.
6. **Vô hiệu cache khi đổi trạng thái tài liệu:** (a) giao dịch DB: tăng `phien_duyet`, `UPDATE query_cache_entries SET vo_hieu_luc = now() WHERE source_snapshot @> '[{"ma_tai_lieu": "..."}]'`; (b) sau commit: xóa key L1 liên quan (best-effort). An toàn thật nằm ở bước kiểm tra `phien_duyet` khi hit, nên Redis xóa chậm vẫn không phục vụ nguồn đã thu hồi.
7. **Langfuse:** trace gửi bất đồng bộ, liên kết qua `ai_trace_id`; Langfuse lỗi không chặn nghiệp vụ.

### Tập trạng thái

| Đối tượng | Trạng thái |
|---|---|
| `care_episodes` | `nhap` → `dang_theo_doi` → `da_ket_thuc` |
| `care_plans` | `nhap` → `da_duyet` → `da_thay_the` |
| `screening_results.ket_qua` | `XANH` / `VANG` / `DO` / `CHUA_DU_DU_LIEU` |
| `care_cases` | `CHO_NHAN` ⇄ `DANG_XU_LY` ⇄ `CHO_BAC_SI` → `HOAN_TAT`; `DA_HUY` |
| `knowledge_documents` | `NHAP` → `DA_DUYET` → `THU_HOI` / `HET_HIEU_LUC` |
| `notifications` | `CHO_GUI` → `DA_GUI` / `DA_HUY` |

## 5. Truy vết 10 use case

| Use case | Bảng |
|---|---|
| `UC-CP-01` Lập/duyệt kế hoạch | `care_episodes`, `care_plans`, `care_events` |
| `UC-CI-01` Phiếu định kỳ | `observations`, `medication_logs`, `screening_results`, `care_cases` |
| `UC-RM-01` Nhắc/xác nhận thuốc | `care_plans.noi_dung`, `medication_logs`, `notifications` |
| `UC-NR-01` Mất phản hồi | `care_plans.noi_dung.theo_doi`, `observations`, `notifications`, `care_cases` |
| `UC-SY-01` Báo triệu chứng (form/chat) | `observations`, `chat_messages`, `screening_results`, `care_cases` |
| `UC-QA-01` Hỏi đáp RAG & Cache | `chat_conversations`, `chat_messages`, `knowledge_documents`, `knowledge_chunk_links`, `medical_knowledge_chunks`, `query_cache_entries`, `agent_plan_templates` |
| `UC-AL-01` Điều dưỡng xử lý | `care_cases`, `care_events`, `ai_summaries` |
| `UC-DR-01` Bác sĩ đánh giá | `care_cases`, `care_plans`, `care_events`, `ai_summaries` |
| `UC-EP-01` Kết thúc/gia hạn | `care_episodes`, `care_cases`, `notifications`, `care_events` |
| `UC-FU-01` Lịch tái khám | `care_episodes`, `notifications`, `care_events` |

`UC-SH-01` (bàn giao ca) nằm ở Hướng phát triển.

## 6. Index chính

| Bảng | Index |
|---|---|
| `observations` | `(ma_dot, tao_luc DESC)`; `(ma_dot, loai, ngay_lich)` cho kiểm tra mất phản hồi |
| `screening_results` | Truy vấn bù: `observations LEFT JOIN screening_results ... WHERE sr.ma IS NULL` dùng index `(ma_observation)` |
| `care_cases` | Partial `(trang_thai, uu_tien) WHERE trang_thai <> 'HOAN_TAT'` cho danh sách việc |
| `query_cache_entries` | HNSW trên `embedding`; GIN `jsonb_path_ops` trên `source_snapshot`; `(het_han_luc)` cho W04 |
| `knowledge_chunk_links` | `(chunk_id)` để lọc kết quả vector theo tài liệu đã duyệt |
| `agent_plan_templates` | HNSW trên `embedding`; `(intent)`; `(het_han_luc)` cho W04 |
| `notifications` | `(nguoi_nhan, da_doc_luc)` |

## 7. Đánh đổi so với bản 28 bảng

| Mất | Ảnh hưởng ở mức đồ án | Bù đắp |
|---|---|---|
| Lease + phục hồi sàng lọc (`screening_jobs`) | Server chết giữa chừng có thể làm chậm sàng lọc | W03 quét quan sát chưa có kết quả mỗi phút |
| Nhiệm vụ sinh trước (`task_occurrences`) | Không có bản ghi "nhiệm vụ" độc lập | Lần dùng định danh bằng `(med_key, ngay, gio)` + partial unique |
| Khóa lạc quan `phien_ban_cap_nhat` | Hai người sửa nội dung hồ sơ cùng lúc: ghi sau thắng | Nhận việc vẫn nguyên tử qua `WHERE nguoi_xu_ly_id IS NULL` |
| `clinical_reviews` nhiều vòng | Mỗi hồ sơ một quyết định hiện hành | Lịch sử đính chính trong `care_events` |
| `audit_events` tổng quát | Không truy vết mọi thao tác hệ thống | `care_events` theo đợt + trace Langfuse |
| `ruleset_versions` trong DB | Duyệt quy tắc qua Git, không qua UI | `rule_version` trên mỗi kết quả |

## 8. Hướng phát triển

Khi đưa vào môi trường thật: tách `task_occurrences` và `screening_jobs` có lease; thêm `audit_events` tổng quát (kể cả truy cập đọc); `clinical_reviews` nhiều vòng; `ruleset_versions` có duyệt; ca trực và bàn giao (`UC-SH-01`); kênh SMS/push có retry; quản lý tái khám đầy đủ (bảng lịch hẹn riêng, xác nhận đi khám, kết quả khám).
