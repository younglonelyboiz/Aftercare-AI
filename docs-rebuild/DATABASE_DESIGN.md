# Thiết kế cơ sở dữ liệu Aftercare AI — Bản MVP Đồ án (28 bảng)

Ngày 29/11/2026. **Bản đề xuất để kiểm tra và triển khai đồ án; chỉ thiết kế, chưa tạo bảng vật lý.** PostgreSQL + `pgvector` là nền tảng dự kiến theo dự án hiện có. Dữ liệu nghiệp vụ cũ không cần chuyển; kho vector cũ được giữ nguyên.

Tài liệu sử dụng tên bảng và trường bằng tiếng Việt không dấu/có dấu trên sơ đồ ERD kèm tên kỹ thuật đối chiếu (`snake_case`) trong từ điển dữ liệu. Xem [luồng dữ liệu](DATA_FLOW.md), [9 use case MVP](03-USE_CASES.md) và [phạm vi](01-SCOPE.md).

## Lựa chọn thiết kế cốt lõi (MVP Đồ án 28 bảng)

Bản **28 bảng** (27 bảng mới + 1 bảng vector cũ `medical_knowledge_chunks` giữ nguyên) tập trung toàn bộ vào phần lõi chứng minh luận điểm đồ án: **sàng lọc an toàn theo quy tắc, chuyển cảnh báo/bác sĩ có kiểm soát tranh chấp, bất biến phiên bản kế hoạch, idempotency, RAG có nguồn trích dẫn và Two-Layer Query Cache theo [ADR-001](decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md)**.

Các lựa chọn đánh đổi có chủ đích cho phạm vi đồ án:

- **Đội điều dưỡng chung & bác sĩ phụ trách trên đợt:** gắn `ma_bac_si_phu_trach` và thông tin gia hạn/kết thúc trực tiếp trên `care_episodes` (lưu lịch sử đổi vào `audit_events`); dùng `nguoi_xu_ly_id`, `phien_ban_cap_nhat` và hướng dẫn/hạn/bằng chứng ngay trên `care_cases` kèm `clinical_reviews` cho bác sĩ. Nghiệp vụ chia ca trực 24/7 và bàn giao ca (`UC-SH-01` / `F-11`) được hoãn sang **Hướng phát triển** cùng quản lý tái khám (`UC-FU-01` / `F-13`).
- **Lịch lặp & biểu mẫu hen suyễn cố định dùng `jsonb` kiểm định Pydantic:** lịch dùng `item_schedules.khung_gio` (`[{slot_key, time}]`) và `thu_trong_tuan?` (`[1..7]`), vẫn sinh từng `task_occurrences` cụ thể với khóa `khoa_lan_thuc_hien`; phiếu định kỳ và triệu chứng dùng `checkins.answers` và `symptom_reports.findings` thay cho hệ EAV động, giữ nguyên phân biệt `CHUA_DO` / `KHONG_CO_THIET_BI` với `0` / `false`.
- **Tham chiếu AI gọn nhẹ:** `ai_summaries` lưu danh sách nguồn đã dùng trong `source_refs jsonb`; `query_cache_entries` lưu `source_snapshot jsonb` kèm GIN index và kiểm tra lại `knowledge_releases` hiện hành khi cache hit.
- **Chống trùng và thử lại trực tiếp trên bảng chính:** `checkins`, `medication_reports`, `symptom_reports` dùng `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung`; sàng lọc dùng lease trên `screening_jobs`; thông báo trong ứng dụng dùng cột trạng thái và bộ đếm thử lại ngay trên `notifications`.

## 1. Kiến trúc dữ liệu lai (Quan hệ lõi + JSONB kiểm định)

Thiết kế áp dụng **kiến trúc lai thực dụng trên PostgreSQL**:
- **Chuẩn hóa quan hệ (hướng 3NF + khóa ngoại chặt)** cho toàn bộ phần lõi cần toàn vẹn giao dịch, phiên bản và truy vết: tài khoản, bệnh nhân, đợt theo dõi, phiên bản kế hoạch, nhiệm vụ từng lần, hồ sơ xử lý, nguồn hồ sơ, đánh giá bác sĩ, lịch sử xử lý, hội thoại, trích dẫn và phê duyệt tài liệu/quy tắc.
- **Phi chuẩn hóa có chủ đích bằng `jsonb`** (kiểm định cấu trúc bằng Pydantic schema trước khi ghi) cho bộ câu hỏi cố định của một bệnh lý (`checkins.answers`, `symptom_reports.findings`), lịch lặp (`item_schedules.khung_gio`, `thu_trong_tuan`), bản chụp đầu vào quy tắc (`screening_jobs.ban_chup_dau_vao`), tham chiếu phụ trợ (`ai_summaries.source_refs`, `query_cache_entries.source_snapshot`) và nhật ký (`audit_events.tom_tat_thay_doi`).

## 2. Quy ước đọc sơ đồ

- `PK`: khóa chính; `FK`: khóa ngoại; `UK`: duy nhất. Khóa ghép và ràng buộc có điều kiện được ghi trong từ điển.
- `uuid`: mã mới; `varchar`/`text`: chữ; `int`/`numeric`: số; `boolean`: có/không; `date`: ngày; `timestamptz`: thời điểm có múi giờ; `jsonb`: dữ liệu cấu trúc được kiểm định schema; `vector`: embedding `pgvector`.
- Trường ghi `?` trong từ điển có thể để trống (`NULL`). Trên sơ đồ, chú thích “có thể trống” mang cùng nghĩa.
- `||` là đúng một; `|o` là không hoặc một; `o{` là không hoặc nhiều. Sơ đồ chỉ vẽ FK nghiệp vụ chính để dễ đọc; mọi FK còn lại vẫn liệt kê đủ trong từ điển.
- Lưu thời điểm UTC, hiển thị `Asia/Ho_Chi_Minh`; quy tắc lặp lưu ngày/giờ địa phương và múi giờ.

## 3. Tài khoản, bệnh nhân và đợt theo dõi (3 bảng)

Bỏ `shifts`, `shift_members`, `episode_clinicians` và `episode_decisions`; giữ một đội điều dưỡng chung (theo phân quyền vai trò) và bác sĩ phụ trách trên đợt theo dõi.

```mermaid
erDiagram
    "Tài khoản" |o--o| "Bệnh nhân" : "ma_tai_khoan"
    "Bệnh nhân" ||--o{ "Đợt theo dõi" : "ma_benh_nhan"
    "Tài khoản" ||--o{ "Đợt theo dõi" : "ma_bac_si_phu_trach"
    "Tài khoản" {
        uuid ma PK
        varchar ten_dang_nhap UK
        text mat_khau_bam
        varchar ten_hien_thi
        varchar vai_tro
        boolean dang_hoat_dong
        timestamptz tao_luc
    }
    "Bệnh nhân" {
        uuid ma PK
        uuid ma_tai_khoan FK,UK "có thể trống"
        varchar ma_benh_nhan UK
        varchar ho_ten
        date ngay_sinh "có thể trống"
        varchar so_dien_thoai "có thể trống"
    }
    "Đợt theo dõi" {
        uuid ma PK
        uuid ma_benh_nhan FK
        uuid ma_bac_si_phu_trach FK
        uuid nguoi_tao FK
        timestamptz xuat_vien_luc "có thể trống"
        timestamptz bat_dau_luc "có thể trống"
        timestamptz ket_thuc_du_kien "có thể trống"
        timestamptz ket_thuc_luc "có thể trống"
        varchar trang_thai
        varchar ly_do_bat_dau
        uuid nguoi_quyet_dinh FK "có thể trống"
        text ly_do_quyet_dinh "có thể trống"
    }
```

### Từ điển dữ liệu

| Bảng và tên kỹ thuật đối chiếu | Trường, liên kết và quy tắc |
|---|---|
| **Tài khoản** (`users`) | `ma` uuid PK; `ten_dang_nhap` varchar UK; `mat_khau_bam` text; `ten_hien_thi` varchar; `vai_tro` varchar; `dang_hoat_dong` boolean; `tao_luc` timestamptz. **Quy tắc:** Vai trò cố định: `benh_nhan`, `dieu_duong`, `bac_si`, `quan_tri_vien`. Không lưu mật khẩu thô; admin không mặc nhiên đọc hồ sơ y tế. |
| **Bệnh nhân** (`patients`) | `ma` uuid PK; `ma_tai_khoan?` uuid FK,UK → Tài khoản; `ma_benh_nhan` varchar UK; `ho_ten` varchar; `ngay_sinh?` date; `so_dien_thoai?` varchar. **Quy tắc:** Có hồ sơ mô phỏng trước khi liên kết tài khoản; tài khoản liên kết phải có vai trò `benh_nhan`. Không lưu tuổi suy diễn. |
| **Đợt theo dõi** (`care_episodes`) | `ma` uuid PK; `ma_benh_nhan` uuid FK → Bệnh nhân; `ma_bac_si_phu_trach` uuid FK → Tài khoản; `nguoi_tao` uuid FK → Tài khoản; `xuat_vien_luc?` timestamptz; `bat_dau_luc?` timestamptz; `ket_thuc_du_kien?` timestamptz; `ket_thuc_luc?` timestamptz; `trang_thai` varchar; `ly_do_bat_dau` varchar; `nguoi_quyet_dinh?` uuid FK → Tài khoản; `ly_do_quyet_dinh?` text. **Quy tắc:** Trạng thái `nhap` / `dang_theo_doi` / `da_ket_thuc`. `ly_do_bat_dau`: `SAU_XUAT_VIEN` hoặc `SAU_TAI_KHAM`. `ma_bac_si_phu_trach` phải là tài khoản vai trò `bac_si`; mọi lần gia hạn/kết thúc hoặc đổi bác sĩ phụ trách đều ghi bản ghi bất biến vào `audit_events`. Hết `ket_thuc_du_kien` không tự đóng đợt. |

## 4. Kế hoạch có phiên bản, lịch và nhiệm vụ (6 bảng)

Nội dung kế hoạch bất biến theo phiên bản; lịch lặp gộp thành `jsonb` trên `Quy tắc lịch` để giảm bảng nối mà vẫn giữ `Nhiệm vụ cụ thể` từng lần và khóa chống trùng `khoa_lan_thuc_hien`.

```mermaid
erDiagram
    "Đợt theo dõi" ||--o{ "Phiên bản kế hoạch" : "ma_dot"
    "Phiên bản kế hoạch" |o--o| "Phiên bản kế hoạch" : "ma_ban_truoc"
    "Phiên bản kế hoạch" ||--o{ "Mục kế hoạch" : "ma_phien_ban"
    "Mục kế hoạch" ||--o| "Chi tiết thuốc" : "ma_muc"
    "Mục kế hoạch" ||--o{ "Quy tắc lịch" : "ma_muc"
    "Quy tắc lịch" ||--o{ "Nhiệm vụ cụ thể" : "ma_lich"
    "Nhiệm vụ cụ thể" |o--o{ "Ghi nhận dùng thuốc" : "ma_nhiem_vu"
    "Chi tiết thuốc" |o--o{ "Ghi nhận dùng thuốc" : "ma_thuoc_khi_can"
    "Phiên bản kế hoạch" {
        uuid ma PK
        uuid ma_dot FK
        int so_phien_ban
        uuid ma_ban_truoc FK "có thể trống"
        varchar trang_thai
        uuid nguoi_tao FK
        uuid bac_si_duyet FK "có thể trống"
        timestamptz duyet_luc "có thể trống"
        timestamptz hieu_luc_tu "có thể trống"
        timestamptz hieu_luc_den "có thể trống"
        text tom_tat_xuat_vien "có thể trống"
        numeric pef_chuan "có thể trống"
        numeric spo2_nen "có thể trống"
        text nguon_chi_so_nen "có thể trống"
        timestamptz chi_so_xac_nhan_luc "có thể trống"
        text huong_dan_hanh_dong
        text ly_do_thay_doi "có thể trống"
    }
    "Mục kế hoạch" {
        uuid ma PK
        uuid ma_phien_ban FK
        uuid khoa_muc
        varchar loai
        varchar tieu_de
        text huong_dan
    }
    "Chi tiết thuốc" {
        uuid ma_muc PK,FK
        varchar ten_thuoc
        text lieu_dung
        varchar don_vi "có thể trống"
        varchar duong_dung "có thể trống"
        varchar cach_dung
        text dieu_kien_khi_can "có thể trống"
    }
    "Quy tắc lịch" {
        uuid ma PK
        uuid ma_muc FK
        varchar kieu_lap
        int cach_so_ngay "có thể trống"
        jsonb thu_trong_tuan "có thể trống"
        jsonb khung_gio
        date ngay_bat_dau
        date ngay_ket_thuc "có thể trống"
        varchar mui_gio
        int cua_so_phan_hoi_phut "có thể trống"
        varchar pham_vi_han
    }
    "Nhiệm vụ cụ thể" {
        uuid ma PK
        uuid ma_lich FK
        uuid khoa_khung_gio
        uuid khoa_lan_thuc_hien
        timestamptz du_kien_luc
        timestamptz han_phan_hoi "có thể trống"
        timestamptz huy_luc "có thể trống"
        text ly_do_huy "có thể trống"
        uuid ma_nhiem_vu_thay_the_moi FK "có thể trống"
    }
    "Ghi nhận dùng thuốc" {
        uuid ma PK
        uuid nguoi_gui FK
        uuid ma_nhiem_vu FK "có thể trống"
        uuid ma_thuoc_khi_can FK "có thể trống"
        timestamptz dung_thuc_te_luc "có thể trống"
        timestamptz ghi_nhan_luc
        varchar nguon
        varchar noi_dung_xac_nhan
        uuid ma_ban_truoc FK,UK "có thể trống"
        varchar khoa_chong_trung
        varchar ma_bam_noi_dung
    }
```

### Từ điển dữ liệu

| Bảng và tên kỹ thuật đối chiếu | Trường, liên kết và quy tắc |
|---|---|
| **Phiên bản kế hoạch** (`plan_versions`) | `ma` uuid PK; `ma_dot` uuid FK → Đợt theo dõi; `so_phien_ban` int; `ma_ban_truoc?` uuid FK → Phiên bản kế hoạch; `trang_thai` varchar; `nguoi_tao` uuid FK → Tài khoản; `bac_si_duyet?` uuid FK → Tài khoản; `duyet_luc?` timestamptz; `hieu_luc_tu?` timestamptz; `hieu_luc_den?` timestamptz; `tom_tat_xuat_vien?` text; `pef_chuan?` numeric; `spo2_nen?` numeric; `nguon_chi_so_nen?` text; `chi_so_xac_nhan_luc?` timestamptz; `huong_dan_hanh_dong` text; `ly_do_thay_doi?` text. **Quy tắc:** Duy nhất `(ma_dot, so_phien_ban)`, số > 0; bản trước cùng đợt. Trạng thái `nhap` / `da_duyet` / `da_ngung_hieu_luc`. Nội dung đã duyệt bất biến; thiếu chỉ số nền để NULL, không mặc định 500/98. Chỉ bác sĩ phụ trách đợt được duyệt. |
| **Mục kế hoạch** (`plan_items`) | `ma` uuid PK; `ma_phien_ban` uuid FK → Phiên bản kế hoạch; `khoa_muc` uuid; `loai` varchar; `tieu_de` varchar; `huong_dan` text. **Quy tắc:** Duy nhất `(ma_phien_ban, khoa_muc)`. `khoa_muc` giữ danh tính mục qua nhiều phiên bản. Loại: `thuoc` / `theo_doi_dinh_ky` / `huong_dan`. |
| **Chi tiết thuốc** (`medication_details`) | `ma_muc` uuid PK,FK → Mục kế hoạch; `ten_thuoc` varchar; `lieu_dung` text; `don_vi?` varchar; `duong_dung?` varchar; `cach_dung` varchar; `dieu_kien_khi_can?` text. **Quy tắc:** Mỗi mục loại `thuoc` có đúng một chi tiết. `cach_dung`: `theo_lich` hoặc `khi_can`. Thuốc khi cần không sinh nhiệm vụ cố định. |
| **Quy tắc lịch** (`item_schedules`) | `ma` uuid PK; `ma_muc` uuid FK → Mục kế hoạch; `kieu_lap` varchar; `cach_so_ngay?` int; `thu_trong_tuan?` jsonb; `khung_gio` jsonb; `ngay_bat_dau` date; `ngay_ket_thuc?` date; `mui_gio` varchar; `cua_so_phan_hoi_phut?` int; `pham_vi_han` varchar. **Quy tắc:** `kieu_lap`: `moi_n_ngay` (dùng `cach_so_ngay` > 0) hoặc `theo_thu_trong_tuan` (dùng `thu_trong_tuan` chứa danh sách số `1..7` không rỗng). `khung_gio` chứa mảng không rỗng các cặp `{"slot_key": uuid, "time": "HH:MM"}` có `slot_key` và `time` duy nhất trong lịch. `pham_vi_han`: `theo_dot` (`ngay_ket_thuc` NULL, sinh theo `ket_thuc_du_kien` đợt) hoặc `han_rieng` (bắt buộc `ngay_ket_thuc`, gia hạn đợt không tự kéo dài thuốc). |
| **Nhiệm vụ cụ thể** (`task_occurrences`) | `ma` uuid PK; `ma_lich` uuid FK → Quy tắc lịch; `khoa_khung_gio` uuid; `khoa_lan_thuc_hien` uuid; `du_kien_luc` timestamptz; `han_phan_hoi?` timestamptz; `huy_luc?` timestamptz; `ly_do_huy?` text; `ma_nhiem_vu_thay_the_moi?` uuid FK → Nhiệm vụ cụ thể. **Quy tắc:** Duy nhất `(ma_lich, khoa_khung_gio, du_kien_luc)`. Tối đa một bản ghi chưa hủy (`huy_luc IS NULL`) cho mỗi `khoa_lan_thuc_hien`. `ma_nhiem_vu_thay_the_moi` nằm trên bản cũ đã hủy trỏ sang bản mới thay thế. Quá hạn/hoàn thành suy từ `han_phan_hoi` và phản hồi hợp lệ. |
| **Ghi nhận dùng thuốc** (`medication_reports`) | `ma` uuid PK; `nguoi_gui` uuid FK → Tài khoản; `ma_nhiem_vu?` uuid FK → Nhiệm vụ cụ thể; `ma_thuoc_khi_can?` uuid FK → Chi tiết thuốc; `dung_thuc_te_luc?` timestamptz; `ghi_nhan_luc` timestamptz; `nguon` varchar; `noi_dung_xac_nhan` varchar; `ma_ban_truoc?` uuid FK,UK → Ghi nhận dùng thuốc; `khoa_chong_trung` varchar; `ma_bam_noi_dung` varchar. **Quy tắc:** Đúng một trong `ma_nhiem_vu` (thuốc theo lịch) hoặc `ma_thuoc_khi_can` (thuốc khi cần). Duy nhất `(nguoi_gui, khoa_chong_trung)`: cùng khóa/hash trả bản ghi cũ, khác hash báo xung đột. Cho phép tick bù ngày trước và sửa bằng chuỗi `ma_ban_truoc`; thiếu tick chỉ là chưa xác nhận. |

## 5. Theo dõi định kỳ và báo cáo triệu chứng (3 bảng)

Sử dụng bộ chỉ số hen cố định kiểm định bằng Pydantic schema trong `answers jsonb` và `findings jsonb`, vẫn bảo đảm phân biệt rõ dữ liệu thiếu với `0`/`false` và giữ liên kết tin nhắn gốc khi báo qua chat.

```mermaid
erDiagram
    "Phiên bản kế hoạch" ||--o{ "Phiếu theo dõi định kỳ" : "ma_ke_hoach_ngu_canh"
    "Nhiệm vụ cụ thể" |o--o{ "Phiếu theo dõi định kỳ" : "ma_nhiem_vu"
    "Phiên bản kế hoạch" ||--o{ "Báo cáo triệu chứng" : "ma_ke_hoach_ngu_canh"
    "Báo cáo triệu chứng" |o--o| "Báo cáo triệu chứng" : "ma_bao_cao_truoc"
    "Báo cáo triệu chứng" ||--o{ "Tin nhắn gốc của báo cáo" : "ma_bao_cao"
    "Tin nhắn" ||--o{ "Tin nhắn gốc của báo cáo" : "ma_tin_nhan"
    "Phiếu theo dõi định kỳ" {
        uuid ma PK
        uuid nguoi_gui FK
        uuid ma_ke_hoach_ngu_canh FK
        uuid ma_nhiem_vu FK "có thể trống"
        timestamptz quan_sat_luc "có thể trống"
        timestamptz gui_luc
        jsonb answers
        text ghi_chu "có thể trống"
        varchar khoa_chong_trung
        varchar ma_bam_noi_dung
    }
    "Báo cáo triệu chứng" {
        uuid ma PK
        uuid nguoi_gui FK
        uuid ma_ke_hoach_ngu_canh FK
        varchar kenh
        timestamptz khoi_phat_luc "có thể trống"
        timestamptz bao_luc
        text loi_ke_goc "có thể trống"
        jsonb findings
        varchar trang_thai_lam_ro
        uuid khoa_lan_bao
        uuid ma_bao_cao_truoc FK,UK "có thể trống"
        varchar khoa_chong_trung
        varchar ma_bam_noi_dung
    }
    "Tin nhắn gốc của báo cáo" {
        uuid ma_bao_cao PK,FK
        uuid ma_tin_nhan PK,FK
    }
```

### Từ điển dữ liệu

| Bảng và tên kỹ thuật đối chiếu | Trường, liên kết và quy tắc |
|---|---|
| **Phiếu theo dõi định kỳ** (`checkins`) | `ma` uuid PK; `nguoi_gui` uuid FK → Tài khoản; `ma_ke_hoach_ngu_canh` uuid FK → Phiên bản kế hoạch; `ma_nhiem_vu?` uuid FK → Nhiệm vụ cụ thể; `quan_sat_luc?` timestamptz; `gui_luc` timestamptz; `answers` jsonb; `ghi_chu?` text; `khoa_chong_trung` varchar; `ma_bam_noi_dung` varchar. **Quy tắc:** Duy nhất `(nguoi_gui, khoa_chong_trung)`. `nguoi_gui` phải là bệnh nhân đúng đợt. `answers` lưu cấu trúc kiểm định cho `pef`, `spo2`, `symptoms`, `reliever_puffs`, mỗi mục bắt buộc có trạng thái (`co_du_lieu` / `chua_do` / `khong_co_thiet_bi` / `chua_tra_loi`), không mặc định `0` hay `false` khi thiếu. Tick thuốc kèm phiếu lưu nguyên tử sang `medication_reports` bằng khóa con ổn định trong cùng giao dịch. |
| **Báo cáo triệu chứng** (`symptom_reports`) | `ma` uuid PK; `nguoi_gui` uuid FK → Tài khoản; `ma_ke_hoach_ngu_canh` uuid FK → Phiên bản kế hoạch; `kenh` varchar; `khoi_phat_luc?` timestamptz; `bao_luc` timestamptz; `loi_ke_goc?` text; `findings` jsonb; `trang_thai_lam_ro` varchar; `khoa_lan_bao` uuid; `ma_bao_cao_truoc?` uuid FK,UK → Báo cáo triệu chứng; `khoa_chong_trung` varchar; `ma_bam_noi_dung` varchar. **Quy tắc:** Duy nhất `(nguoi_gui, khoa_chong_trung)`. `kenh`: `form` hoặc `chat`. `findings` lưu từng dữ kiện kèm `trang_thai_du_lieu` và `nguon_ghi_nhan` (`benh_nhan_khai` / `ai_trich_xuat`). Bổ sung khi làm rõ giữ `khoa_lan_bao`, tạo bản mới trỏ `ma_bao_cao_truoc`, không ghi đè dữ liệu đã dùng sàng lọc. Không tự tính hoàn thành nhiệm vụ check-in. |
| **Tin nhắn gốc của báo cáo** (`symptom_message_links`) | `ma_bao_cao` uuid PK,FK → Báo cáo triệu chứng; `ma_tin_nhan` uuid PK,FK → Tin nhắn. **Quy tắc:** Khóa chính ghép `(ma_bao_cao, ma_tin_nhan)`. Tin và báo cáo phải cùng bệnh nhân. |

## 6. Sàng lọc, hồ sơ xử lý và đánh giá bác sĩ (6 bảng)

Giữ nguyên toàn bộ lõi an toàn của đồ án: `Phiên bản bộ quy tắc` bất biến, `Lần sàng lọc` có lease/snapshot/chống trùng, `Hồ sơ xử lý` có khóa lạc quan (`phien_ban_cap_nhat`), `Nguồn hồ sơ xử lý` có `khoa_chuyen_ho_tro` unique chống tạo trùng, `Đánh giá của bác sĩ`, và `Lịch sử xử lý` chỉ thêm.

```mermaid
erDiagram
    "Phiếu theo dõi định kỳ" |o--o{ "Lần sàng lọc" : "ma_phieu"
    "Báo cáo triệu chứng" |o--o{ "Lần sàng lọc" : "ma_bao_cao"
    "Phiên bản bộ quy tắc" |o--o{ "Lần sàng lọc" : "ma_quy_tac"
    "Đợt theo dõi" ||--o{ "Hồ sơ xử lý" : "ma_dot"
    "Phiên bản bộ quy tắc" |o--o{ "Hồ sơ xử lý" : "ma_quy_tac_van_hanh"
    "Hồ sơ xử lý" ||--o{ "Nguồn hồ sơ xử lý" : "ma_ho_so"
    "Lần sàng lọc" |o--o{ "Nguồn hồ sơ xử lý" : "ma_danh_gia"
    "Nhiệm vụ cụ thể" |o--o{ "Nguồn hồ sơ xử lý" : "ma_nhiem_vu"
    "Tin nhắn" |o--o{ "Nguồn hồ sơ xử lý" : "ma_tin_nhan"
    "Hồ sơ xử lý" ||--o{ "Đánh giá của bác sĩ" : "ma_ho_so"
    "Phiên bản kế hoạch" |o--o{ "Đánh giá của bác sĩ" : "ma_ke_hoach_moi"
    "Bản tóm tắt AI" |o--o{ "Đánh giá của bác sĩ" : "ma_tom_tat_da_dung"
    "Hồ sơ xử lý" ||--o{ "Lịch sử xử lý" : "ma_ho_so"
    "Phiên bản bộ quy tắc" {
        uuid ma PK
        varchar ma_bo_quy_tac
        int so_phien_ban
        varchar loai
        jsonb noi_dung
        varchar trang_thai
        uuid nguoi_duyet FK "có thể trống"
        timestamptz duyet_luc "có thể trống"
        timestamptz hieu_luc_tu "có thể trống"
    }
    "Lần sàng lọc" {
        uuid ma PK
        varchar khoa_tac_vu UK
        uuid ma_phieu FK "có thể trống"
        uuid ma_bao_cao FK "có thể trống"
        int lan_danh_gia
        uuid ma_quy_tac FK "có thể trống"
        jsonb ban_chup_dau_vao "có thể trống"
        varchar trang_thai
        varchar chu_lease "có thể trống"
        timestamptz lease_den "có thể trống"
        int phien_lease
        text loi_gan_nhat "có thể trống"
        timestamptz tao_luc
        timestamptz danh_gia_luc "có thể trống"
        varchar ket_qua "có thể trống"
        text ly_do "có thể trống"
        text huong_dan_khan "có thể trống"
        int so_lan_thu
    }
    "Hồ sơ xử lý" {
        uuid ma PK
        uuid ma_dot FK
        varchar loai_viec
        varchar uu_tien
        varchar nguy_co_lam_sang "có thể trống"
        varchar trang_thai
        timestamptz mo_luc
        timestamptz han_phan_hoi "có thể trống"
        uuid ma_quy_tac_van_hanh FK "có thể trống"
        uuid nguoi_xu_ly_id FK "có thể trống"
        timestamptz nhan_luc "có thể trống"
        text huong_dan_tiep_theo "có thể trống"
        timestamptz han_hoan_tat "có thể trống"
        text bang_chung_hoan_tat "có thể trống"
        int phien_ban_cap_nhat
    }
    "Nguồn hồ sơ xử lý" {
        uuid ma PK
        uuid ma_ho_so FK
        uuid ma_danh_gia FK "có thể trống"
        uuid ma_nhiem_vu FK "có thể trống"
        uuid ma_tin_nhan FK "có thể trống"
        timestamptz lien_ket_luc
        text ly_do
        varchar khoa_chuyen_ho_tro UK "có thể trống"
        varchar muc_dich "có thể trống"
        uuid ma_quy_tac_van_hanh FK "có thể trống"
    }
    "Đánh giá của bác sĩ" {
        uuid ma PK
        uuid ma_ho_so FK
        uuid ma_bac_si FK
        timestamptz yeu_cau_luc
        timestamptz nhan_luc "có thể trống"
        timestamptz quyet_dinh_luc "có thể trống"
        varchar trang_thai
        text quyet_dinh "có thể trống"
        text can_cu "có thể trống"
        uuid ma_ke_hoach_moi FK "có thể trống"
        uuid ma_danh_gia_truoc FK "có thể trống"
        uuid ma_tom_tat_da_dung FK "có thể trống"
    }
    "Lịch sử xử lý" {
        uuid ma PK
        uuid ma_ho_so FK
        uuid nguoi_thuc_hien FK "có thể trống"
        varchar loai_tac_nhan
        varchar loai_su_kien
        timestamptz xay_ra_luc
        text noi_dung
        text ly_do "có thể trống"
        varchar trang_thai_truoc "có thể trống"
        varchar trang_thai_sau "có thể trống"
        uuid ma_ho_so_lien_quan FK "có thể trống"
        varchar ket_qua_ra_soat "có thể trống"
    }
```

### Từ điển dữ liệu

| Bảng và tên kỹ thuật đối chiếu | Trường, liên kết và quy tắc |
|---|---|
| **Phiên bản bộ quy tắc** (`ruleset_versions`) | `ma` uuid PK; `ma_bo_quy_tac` varchar; `so_phien_ban` int; `loai` varchar; `noi_dung` jsonb; `trang_thai` varchar; `nguoi_duyet?` uuid FK → Tài khoản; `duyet_luc?` timestamptz; `hieu_luc_tu?` timestamptz. **Quy tắc:** Duy nhất `(ma_bo_quy_tac, so_phien_ban)`. Phân biệt `chuyen_mon` (sàng lọc triệu chứng/chỉ số) và `van_hanh` (ngưỡng mất phản hồi). Cấu hình đã duyệt bất biến. |
| **Lần sàng lọc** (`screening_jobs`) | `ma` uuid PK; `khoa_tac_vu` varchar UK; `ma_phieu?` uuid FK → Phiếu theo dõi định kỳ; `ma_bao_cao?` uuid FK → Báo cáo triệu chứng; `lan_danh_gia` int; `ma_quy_tac?` uuid FK → Phiên bản bộ quy tắc; `ban_chup_dau_vao?` jsonb; `trang_thai` varchar; `chu_lease?` varchar; `lease_den?` timestamptz; `phien_lease` int; `loi_gan_nhat?` text; `tao_luc` timestamptz; `danh_gia_luc?` timestamptz; `ket_qua?` varchar; `ly_do?` text; `huong_dan_khan?` text; `so_lan_thu` int. **Quy tắc:** Đúng một nguồn `ma_phieu` hoặc `ma_bao_cao`. Khóa `screen:{loai_nguon}:{ma_nguon}:{lan_danh_gia}`. API chạy đồng bộ ngay sau lưu phiếu/báo cáo; tác vụ chưa `THANH_CONG` được phục hồi theo lease. `CHUA_DU_DU_LIEU` là kết quả nghiệp vụ hợp lệ, khác `THAT_BAI`. |
| **Hồ sơ xử lý** (`care_cases`) | `ma` uuid PK; `ma_dot` uuid FK → Đợt theo dõi; `loai_viec` varchar; `uu_tien` varchar; `nguy_co_lam_sang?` varchar; `trang_thai` varchar; `mo_luc` timestamptz; `han_phan_hoi?` timestamptz; `ma_quy_tac_van_hanh?` uuid FK → Phiên bản bộ quy tắc; `nguoi_xu_ly_id?` uuid FK → Tài khoản; `nhan_luc?` timestamptz; `huong_dan_tiep_theo?` text; `han_hoan_tat?` timestamptz; `bang_chung_hoan_tat?` text; `phien_ban_cap_nhat` int. **Quy tắc:** `loai_viec`: `canh_bao` / `yeu_cau_lien_he` / `ho_tro_cham_soc`. `trang_thai`: `CHO_NHAN` / `DANG_XU_LY` / `CHO_BAC_SI` / `HOAN_TAT`. Yêu cầu mất phản hồi để `nguy_co_lam_sang` NULL. Nhận việc dùng cập nhật có điều kiện kiểm tra `phien_ban_cap_nhat` để chỉ 1 người nhận thành công. Đóng việc bắt buộc có sự kiện kết quả trong `case_events`; phiếu mới bình thường không tự đóng hồ sơ đang mở. |
| **Nguồn hồ sơ xử lý** (`case_sources`) | `ma` uuid PK; `ma_ho_so` uuid FK → Hồ sơ xử lý; `ma_danh_gia?` uuid FK → Lần sàng lọc; `ma_nhiem_vu?` uuid FK → Nhiệm vụ cụ thể; `ma_tin_nhan?` uuid FK → Tin nhắn; `lien_ket_luc` timestamptz; `ly_do` text; `khoa_chuyen_ho_tro?` varchar UK; `muc_dich?` varchar; `ma_quy_tac_van_hanh?` uuid FK → Phiên bản bộ quy tắc. **Quy tắc:** Đúng một FK nguồn (`ma_danh_gia` / `ma_nhiem_vu` / `ma_tin_nhan`). Dòng mở tự động bắt buộc `khoa_chuyen_ho_tro` unique chống retry tạo 2 hồ sơ; dòng bổ sung bằng chứng để khóa NULL và unique theo `(ma_ho_so, nguồn)`. |
| **Đánh giá của bác sĩ** (`clinical_reviews`) | `ma` uuid PK; `ma_ho_so` uuid FK → Hồ sơ xử lý; `ma_bac_si` uuid FK → Tài khoản; `yeu_cau_luc` timestamptz; `nhan_luc?` timestamptz; `quyet_dinh_luc?` timestamptz; `trang_thai` varchar; `quyet_dinh?` text; `can_cu?` text; `ma_ke_hoach_moi?` uuid FK → Phiên bản kế hoạch; `ma_danh_gia_truoc?` uuid FK → Đánh giá của bác sĩ; `ma_tom_tat_da_dung?` uuid FK → Bản tóm tắt AI. **Quy tắc:** `trang_thai`: `CHO_NHAN` / `DANG_DANH_GIA` / `DA_QUYET_DINH` / `DA_HUY`. Quyết định đã ký bất biến; đính chính tạo bản mới liên kết `ma_danh_gia_truoc`. `ma_ke_hoach_moi` phải cùng đợt với hồ sơ. |
| **Lịch sử xử lý** (`case_events`) | `ma` uuid PK; `ma_ho_so` uuid FK → Hồ sơ xử lý; `nguoi_thuc_hien?` uuid FK → Tài khoản; `loai_tac_nhan` varchar; `loai_su_kien` varchar; `xay_ra_luc` timestamptz; `noi_dung` text; `ly_do?` text; `trang_thai_truoc?` varchar; `trang_thai_sau?` varchar; `ma_ho_so_lien_quan?` uuid FK → Hồ sơ xử lý; `ket_qua_ra_soat?` varchar. **Quy tắc:** Chỉ thêm; lưu mọi thay đổi trạng thái, nhận việc, đổi ưu tiên/hạn và kết quả đóng/chuyển việc khi kết thúc đợt (`HOAN_TAT` hoặc `DA_CHUYEN` gắn `ma_ho_so_lien_quan` cùng bệnh nhân). |

## 7. Hội thoại, kho vector giữ lại, tóm tắt AI và cache (8 bảng)

Giữ nguyên ranh giới kho vector cũ (`medical_knowledge_chunks`), lớp kiểm soát duyệt tài liệu (`knowledge_releases`, `knowledge_chunk_links`), trích dẫn snapshot (`message_citations`), tóm tắt AI (`ai_summaries` với `source_refs jsonb`) và cache ngữ nghĩa L2 theo [ADR-001](decisions/ADR-001-TWO-LAYER-QUERY-CACHING.md) (`query_cache_entries` với `source_snapshot jsonb`).

```mermaid
erDiagram
    "Bệnh nhân" ||--o{ "Cuộc hội thoại" : "ma_benh_nhan"
    "Cuộc hội thoại" ||--o{ "Tin nhắn" : "ma_hoi_thoai"
    "Phiên bản kế hoạch" |o--o{ "Tin nhắn" : "ma_ke_hoach_ngu_canh"
    "Phiên bản tài liệu" ||--o{ "Liên kết đoạn tri thức" : "ma_phien_ban_tai_lieu"
    "Đoạn tri thức vector cũ" ||--o{ "Liên kết đoạn tri thức" : "ma_doan"
    "Tin nhắn" ||--o{ "Nguồn trích dẫn" : "ma_tin_nhan"
    "Phiên bản kế hoạch" |o--o{ "Nguồn trích dẫn" : "ma_ke_hoach"
    "Liên kết đoạn tri thức" |o--o{ "Nguồn trích dẫn" : "ma_lien_ket_doan"
    "Đợt theo dõi" |o--o{ "Bản tóm tắt AI" : "ma_dot"
    "Hồ sơ xử lý" |o--o{ "Bản tóm tắt AI" : "ma_ho_so"
    "Cuộc hội thoại" {
        uuid ma PK
        uuid ma_benh_nhan FK
        varchar tieu_de
        timestamptz tao_luc
    }
    "Tin nhắn" {
        uuid ma PK
        uuid ma_hoi_thoai FK
        int thu_tu
        varchar vai_tro_nguoi_gui
        uuid ma_nguoi_gui FK "có thể trống"
        text noi_dung
        timestamptz tao_luc
        uuid ma_ke_hoach_ngu_canh FK "có thể trống"
        varchar trang_thai_an_toan
        varchar ai_trace_id "có thể trống"
    }
    "Phiên bản tài liệu" {
        uuid ma PK
        varchar khoa_tai_lieu
        varchar nhan_phien_ban
        text dia_chi_nguon "có thể trống"
        varchar ma_bam_noi_dung "có thể trống"
        varchar trang_thai
        uuid nguoi_duyet FK "có thể trống"
        timestamptz duyet_luc "có thể trống"
        int phien_duyet
        timestamptz hieu_luc_tu "có thể trống"
        timestamptz hieu_luc_den "có thể trống"
        timestamptz thu_hoi_luc "có thể trống"
    }
    "Đoạn tri thức vector cũ" {
        int id PK
        varchar chunk_id UK
        text content
        vector embedding
        jsonb metadata "có thể trống"
    }
    "Liên kết đoạn tri thức" {
        uuid ma PK
        uuid ma_phien_ban_tai_lieu FK
        varchar ma_doan FK
        varchar ma_bam_luc_lien_ket
    }
    "Nguồn trích dẫn" {
        uuid ma PK
        uuid ma_tin_nhan FK
        uuid ma_ke_hoach FK "có thể trống"
        uuid ma_lien_ket_doan FK "có thể trống"
        text noi_dung_trich_tai_thoi_diem
        varchar trang "có thể trống"
        varchar ma_bam_noi_dung
    }
    "Bản tóm tắt AI" {
        uuid ma PK
        uuid ma_dot FK "có thể trống"
        uuid ma_ho_so FK "có thể trống"
        varchar muc_dich
        text noi_dung_ai
        jsonb source_refs
        timestamptz tao_luc
        uuid nguoi_kiem_tra FK "có thể trống"
        timestamptz kiem_tra_luc "có thể trống"
        text noi_dung_da_kiem_tra "có thể trống"
        varchar ai_trace_id "có thể trống"
    }
    "Mục cache kiến thức chung" {
        uuid ma PK
        varchar khoa_exact UK
        text cau_hoi_doc_lap
        vector embedding
        varchar intent
        varchar ngon_ngu
        text cau_tra_loi
        jsonb source_snapshot
        varchar guard_version
        varchar prompt_version
        varchar whitelist_version
        varchar embedding_version
        varchar nli_version
        timestamptz tao_luc
        timestamptz het_han_luc
        timestamptz vo_hieu_luc "có thể trống"
    }
```

### Từ điển dữ liệu

| Bảng và tên kỹ thuật đối chiếu | Trường, liên kết và quy tắc |
|---|---|
| **Cuộc hội thoại** (`chat_conversations`) | `ma` uuid PK; `ma_benh_nhan` uuid FK → Bệnh nhân; `tieu_de` varchar; `tao_luc` timestamptz. **Quy tắc:** Hội thoại của bệnh nhân với chatbot. |
| **Tin nhắn** (`chat_messages`) | `ma` uuid PK; `ma_hoi_thoai` uuid FK → Cuộc hội thoại; `thu_tu` int; `vai_tro_nguoi_gui` varchar; `ma_nguoi_gui?` uuid FK → Tài khoản; `noi_dung` text; `tao_luc` timestamptz; `ma_ke_hoach_ngu_canh?` uuid FK → Phiên bản kế hoạch; `trang_thai_an_toan` varchar; `ai_trace_id?` varchar. **Quy tắc:** Duy nhất `(ma_hoi_thoai, thu_tu)`. `trang_thai_an_toan`: `CHUA_KIEM_TRA` / `DUOC_PHEP` / `CAN_LAM_RO` / `BI_CHAN` / `LOI_KIEM_TRA` (không phải kết luận bệnh nhân an toàn). `ai_trace_id` liên kết Langfuse, không phải điều kiện lưu DB. |
| **Phiên bản tài liệu** (`knowledge_releases`) | `ma` uuid PK; `khoa_tai_lieu` varchar; `nhan_phien_ban` varchar; `dia_chi_nguon?` text; `ma_bam_noi_dung?` varchar; `trang_thai` varchar; `nguoi_duyet?` uuid FK → Tài khoản; `duyet_luc?` timestamptz; `phien_duyet` int; `hieu_luc_tu?` timestamptz; `hieu_luc_den?` timestamptz; `thu_hoi_luc?` timestamptz. **Quy tắc:** Duy nhất `(khoa_tai_lieu, nhan_phien_ban)`. Trạng thái `NHAP` / `DA_DUYET` / `THU_HOI` / `HET_HIEU_LUC`. Mọi thay đổi duyệt/thu hồi/hiệu lực tăng `phien_duyet` và vô hiệu các mục cache phụ thuộc ngay trong giao dịch. |
| **Đoạn tri thức vector cũ** (`medical_knowledge_chunks`) | `id` int PK; `chunk_id` varchar UK; `content` text; `embedding` vector; `metadata?` jsonb. **Quy tắc:** Bảng hiện có trong DB giữ nguyên toàn bộ cấu trúc, dữ liệu và embedding 1024 chiều. |
| **Liên kết đoạn tri thức** (`knowledge_chunk_links`) | `ma` uuid PK; `ma_phien_ban_tai_lieu` uuid FK → Phiên bản tài liệu; `ma_doan` varchar FK → Đoạn tri thức vector cũ (`chunk_id`); `ma_bam_luc_lien_ket` varchar. **Quy tắc:** Duy nhất `(ma_phien_ban_tai_lieu, ma_doan)`. Chỉ đoạn có liên kết thuộc tài liệu `DA_DUYET` mới được dùng cho RAG và cache. |
| **Nguồn trích dẫn** (`message_citations`) | `ma` uuid PK; `ma_tin_nhan` uuid FK → Tin nhắn; `ma_ke_hoach?` uuid FK → Phiên bản kế hoạch; `ma_lien_ket_doan?` uuid FK → Liên kết đoạn tri thức; `noi_dung_trich_tai_thoi_diem` text; `trang?` varchar; `ma_bam_noi_dung` varchar. **Quy tắc:** Đúng một nguồn `ma_ke_hoach` hoặc `ma_lien_ket_doan`. Lưu bản trích snapshot tại thời điểm trả lời để nguồn đổi không làm sai câu trả lời cũ. |
| **Bản tóm tắt AI** (`ai_summaries`) | `ma` uuid PK; `ma_dot?` uuid FK → Đợt theo dõi; `ma_ho_so?` uuid FK → Hồ sơ xử lý; `muc_dich` varchar; `noi_dung_ai` text; `source_refs` jsonb; `tao_luc` timestamptz; `nguoi_kiem_tra?` uuid FK → Tài khoản; `kiem_tra_luc?` timestamptz; `noi_dung_da_kiem_tra?` text; `ai_trace_id?` varchar. **Quy tắc:** Đúng một phạm vi `ma_dot` hoặc `ma_ho_so`. `source_refs` chứa danh sách nguồn `{type, id}` đã tổng hợp. Tách riêng `noi_dung_ai` và `noi_dung_da_kiem_tra`. |
| **Mục cache kiến thức chung** (`query_cache_entries`) | `ma` uuid PK; `khoa_exact` varchar UK; `cau_hoi_doc_lap` text; `embedding` vector; `intent` varchar; `ngon_ngu` varchar; `cau_tra_loi` text; `source_snapshot` jsonb; `guard_version` varchar; `prompt_version` varchar; `whitelist_version` varchar; `embedding_version` varchar; `nli_version` varchar; `tao_luc` timestamptz; `het_han_luc` timestamptz; `vo_hieu_luc?` timestamptz. **Quy tắc:** Chỉ lưu câu hỏi kiến thức chung thuộc whitelist sinh/kiểm tra trong ngữ cảnh cô lập. `source_snapshot` lưu mảng `[{chunk_link_id, chunk_id, content_hash, phien_duyet}]` (đánh GIN index). Khi hit luôn kiểm tra trực tiếp `knowledge_releases` còn `DA_DUYET`, đúng `phien_duyet` và chạy lại `OutputPolicyGuard` trước khi trả lời. |

## 8. Thông báo và nhật ký kiểm toán (2 bảng)

```mermaid
erDiagram
    "Tài khoản" ||--o{ "Thông báo" : "nguoi_nhan"
    "Nhiệm vụ cụ thể" |o--o{ "Thông báo" : "ma_nhiem_vu"
    "Hồ sơ xử lý" |o--o{ "Thông báo" : "ma_ho_so"
    "Đợt theo dõi" |o--o{ "Thông báo" : "ma_dot"
    "Tài khoản" |o--o{ "Nhật ký kiểm toán" : "nguoi_thuc_hien"
    "Thông báo" {
        uuid ma PK
        uuid nguoi_nhan FK
        uuid ma_nhiem_vu FK "có thể trống"
        uuid ma_ho_so FK "có thể trống"
        uuid ma_dot FK "có thể trống"
        varchar loai
        timestamptz du_kien_gui
        text noi_dung_gui
        varchar khoa_chong_trung UK
        varchar trang_thai_phat_hanh
        int so_lan_thu
        text loi_gan_nhat "có thể trống"
        timestamptz huy_luc "có thể trống"
        timestamptz phat_hanh_luc "có thể trống"
        timestamptz da_doc_luc "có thể trống"
    }
    "Nhật ký kiểm toán" {
        uuid ma PK
        uuid nguoi_thuc_hien FK "có thể trống"
        varchar loai_tac_nhan
        varchar hanh_dong
        varchar loai_doi_tuong
        varchar ma_doi_tuong
        timestamptz xay_ra_luc
        text ly_do "có thể trống"
        varchar ma_theo_doi
        jsonb tom_tat_thay_doi
    }
```

### Từ điển dữ liệu

| Bảng và tên kỹ thuật đối chiếu | Trường, liên kết và quy tắc |
|---|---|
| **Thông báo** (`notifications`) | `ma` uuid PK; `nguoi_nhan` uuid FK → Tài khoản; `ma_nhiem_vu?` uuid FK → Nhiệm vụ cụ thể; `ma_ho_so?` uuid FK → Hồ sơ xử lý; `ma_dot?` uuid FK → Đợt theo dõi; `loai` varchar; `du_kien_gui` timestamptz; `noi_dung_gui` text; `khoa_chong_trung` varchar UK; `trang_thai_phat_hanh` varchar; `so_lan_thu` int; `loi_gan_nhat?` text; `huy_luc?` timestamptz; `phat_hanh_luc?` timestamptz; `da_doc_luc?` timestamptz. **Quy tắc:** MVP chỉ dùng thông báo trong ứng dụng. Tối đa một FK nguồn (`ma_nhiem_vu` / `ma_ho_so` / `ma_dot`). `trang_thai_phat_hanh`: `CHO_PHAT_HANH` / `DA_PHAT_HANH` / `THAT_BAI` / `DA_HUY`. Nhân viên xem được lỗi phát hành (`THAT_BAI`, `loi_gan_nhat`) để phân biệt với đã phát hành (`DA_PHAT_HANH`) nhưng bệnh nhân chưa đọc/chưa phản hồi. |
| **Nhật ký kiểm toán** (`audit_events`) | `ma` uuid PK; `nguoi_thuc_hien?` uuid FK → Tài khoản; `loai_tac_nhan` varchar; `hanh_dong` varchar; `loai_doi_tuong` varchar; `ma_doi_tuong` varchar; `xay_ra_luc` timestamptz; `ly_do?` text; `ma_theo_doi` varchar; `tom_tat_thay_doi` jsonb. **Quy tắc:** Chỉ thêm; lưu cả hành động từ chối quyền, gia hạn/kết thúc đợt và thay đổi trạng thái duyệt nguồn/quy tắc. |

## 9. Ràng buộc cốt lõi, trạng thái và ngoại lệ có chủ đích

### 9.1. Ràng buộc nghiệp vụ và giao dịch chính

1. **Khởi tạo đợt & quyền:** Quyền tiếp nhận tạo `care_episodes` (gán `ma_bac_si_phu_trach`) + `audit_events` trong một giao dịch; sau đó chỉ bác sĩ phụ trách của đợt được lập/duyệt `plan_versions` và gia hạn/kết thúc đợt. Admin không mặc nhiên đọc hồ sơ và hội thoại.
2. **Thay kế hoạch & khóa nhiệm vụ:** Phiên bản đã duyệt bất biến. Khi duyệt bản mới: vô hiệu bản cũ, giữ nguyên nhiệm vụ quá khứ, hủy các nhiệm vụ tương lai bị ảnh hưởng và trỏ `ma_nhiem_vu_thay_the_moi` sang nhiệm vụ mới; tối đa 1 nhiệm vụ chưa hủy cho mỗi `khoa_lan_thuc_hien`. Hủy thông báo `CHO_PHAT_HANH` tương ứng.
3. **Gia hạn & kết thúc đợt:** Lịch `theo_dot` sinh bổ sung đến `ket_thuc_du_kien` mới; lịch `han_rieng` giữ nguyên `ngay_ket_thuc` (muốn kéo dài thuốc phải duyệt `plan_versions` mới). Khi kết thúc đợt: kiểm tra mọi `care_cases` mở thuộc đợt phải được đóng (`HOAN_TAT`) hoặc chuyển sang hồ sơ mới cùng bệnh nhân (`DA_CHUYEN` trong `case_events` và chốt hồ sơ cũ `HOAN_TAT`). Kết thúc theo dõi không mặc nhiên dừng thuốc.
4. **Chống gửi trùng & gửi gộp:** `checkins`, `medication_reports`, `symptom_reports` kiểm tra `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung` cùng giao dịch lưu dữ liệu. Khi phiếu check-in tick kèm thuốc, `checkins` và các `medication_reports` (dùng khóa con theo `ma_nhiem_vu`) cùng thành công hoặc cùng rollback.
5. **Sàng lọc đồng bộ + phục hồi & chuyển hỗ trợ:** API lưu phiếu/báo cáo + `screening_jobs` (`khoa_tac_vu` UK), sau đó nhận lease (`phien_lease`) chạy quy tắc tức thời và ghi kết quả + mở/nối `care_cases` qua `case_sources.khoa_chuyen_ho_tro` UK trong một giao dịch. Hướng dẫn khẩn hiển thị ngay theo quy tắc, không chờ DB hay LLM. Nếu lỗi giữa chừng, tác vụ phục hồi lấy lease còn hiệu lực xử lý lại cùng khóa mà không tạo hồ sơ trùng.
6. **RAG, Cache ADR-001 & Langfuse:** Cache L1/L2 chỉ dùng sau kiểm tra an toàn/policy cho câu hỏi kiến thức chung thuộc whitelist. Mọi cache hit kiểm tra lại `knowledge_releases.trang_thai = 'DA_DUYET'` và `phien_duyet` hiện hành + chạy lại `OutputPolicyGuard`. Trace gửi bất đồng bộ tới Langfuse qua `ai_trace_id`; Langfuse lỗi không làm mất dữ liệu hay chặn luồng nghiệp vụ.

### 9.2. Tập trạng thái bắt buộc

| Đối tượng | Trạng thái hợp lệ | Ghi chú |
|---|---|---|
| `care_episodes` | `nhap` → `dang_theo_doi` → `da_ket_thuc` | Hết ngày dự kiến vẫn giữ `dang_theo_doi` cho tới khi bác sĩ quyết định. |
| `plan_versions` | `nhap` → `da_duyet` → `da_ngung_hieu_luc` | `da_duyet` bất biến nội dung. |
| `screening_jobs` | `CHO_CHUAN_BI` → `CHO_CHAY` → `DANG_CHAY` → `THANH_CONG` / `THAT_BAI` | `CHUA_DU_DU_LIEU` là giá trị `ket_qua`, không phải `THAT_BAI`. |
| `care_cases` | `CHO_NHAN` → `DANG_XU_LY` ↔ `CHO_BAC_SI` → `HOAN_TAT` | Nhận việc dùng khóa lạc quan `phien_ban_cap_nhat`. |
| `clinical_reviews` | `CHO_NHAN` → `DANG_DANH_GIA` → `DA_QUYET_DINH` / `DA_HUY` | Sửa quyết định đã ký tạo bản mới trỏ `ma_danh_gia_truoc`. |
| `chat_messages` | `CHUA_KIEM_TRA` → `DUOC_PHEP` / `CAN_LAM_RO` / `BI_CHAN` / `LOI_KIEM_TRA` | Kết quả kiểm tra nội dung, không đồng nghĩa bệnh nhân an toàn lâm sàng. |
| `knowledge_releases` | `NHAP` → `DA_DUYET` → `THU_HOI` / `HET_HIEU_LUC` | Đổi trạng thái tăng `phien_duyet` và vô hiệu cache liên quan. |
| `notifications` | `CHO_PHAT_HANH` → `DA_PHAT_HANH` / `THAT_BAI` / `DA_HUY` | `da_doc_luc` chỉ ghi khi người nhận đọc trên app. |

### 9.3. Truy vết use case (9 use case MVP đồ án)

| Use case | Nhóm bảng chịu trách nhiệm |
|---|---|
| `UC-CP-01` — Lập/duyệt kế hoạch | `care_episodes`, `plan_versions`, `plan_items`, `medication_details`, `item_schedules`, `task_occurrences`, `audit_events`. |
| `UC-CI-01` — Phiếu định kỳ | `checkins`, `screening_jobs`, `care_cases`, `case_sources`. |
| `UC-RM-01` — Nhắc/xác nhận thuốc | `medication_details`, `task_occurrences`, `medication_reports`, `notifications`. |
| `UC-NR-01` — Mất phản hồi | `task_occurrences`, `checkins`, `notifications`, `ruleset_versions`, `care_cases`, `case_sources`. |
| `UC-SY-01` — Báo triệu chứng | `symptom_reports`, `symptom_message_links`, `screening_jobs`. |
| `UC-QA-01` — Hỏi đáp RAG & Cache | `chat_conversations`, `chat_messages`, `message_citations`, `knowledge_releases`, `knowledge_chunk_links`, `medical_knowledge_chunks`, `query_cache_entries`. |
| `UC-AL-01` — Điều dưỡng xử lý | `care_cases`, `case_sources`, `case_events`, `ai_summaries`. |
| `UC-DR-01` — Bác sĩ đánh giá | `clinical_reviews`, `care_cases`, `plan_versions`, `case_events`. |
| `UC-EP-01` — Kết thúc/gia hạn | `care_episodes`, `case_events`, `task_occurrences`, `notifications`, `audit_events`. |

*(Ghi chú: `UC-SH-01` Bàn giao ca trực và `UC-FU-01` Quản lý tái khám được đưa sang phần Hướng phát triển ngoài phạm vi MVP đồ án; giữ nguyên mã các use case còn lại để không lệch tài liệu đối chiếu.)*
