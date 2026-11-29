# Luồng dữ liệu Aftercare AI

Tài liệu mô tả luồng mục tiêu của bản xây lại, tương ứng [thiết kế DB đã rà soát chuẩn hóa](DATABASE_DESIGN.md). Nội dung và sơ đồ bằng tiếng Việt, trình bày theo mẫu người dùng cung cấp. Đây là thiết kế, không khẳng định hệ thống hiện tại đã chạy các luồng này.

Mô hình hiện hành là bản **28 bảng (27 bảng mới + 1 bảng vector cũ)** trong [DB](DATABASE_DESIGN.md). Sàng lọc giữ một kết quả cuối trên `screening_jobs`, khóa chuyển hỗ trợ nằm trên `case_sources`, lịch/biểu mẫu/chi tiết cố định dùng `jsonb` kiểm định theo Pydantic schema, thông báo MVP chỉ trong ứng dụng và trace kỹ thuật AI ở Langfuse. Lịch trực ca và bàn giao ca (`UC-SH-01`) được hoãn sang hướng phát triển ngoài phạm vi MVP đồ án.

## 1. Phạm vi và đầu ra

Aftercare AI hỗ trợ theo dõi hen sau xuất viện trên dữ liệu mô phỏng. Bác sĩ phụ trách đợt xác nhận kế hoạch; bệnh nhân thực hiện nhiệm vụ và báo tình trạng; đội điều dưỡng chung tiếp nhận và xử lý hồ sơ; bác sĩ quyết định chuyên môn khi được chuyển đánh giá.

Đầu ra cần lưu được: phiên bản kế hoạch chính thức, từng lần thực hiện theo lịch, dữ liệu bệnh nhân gửi, căn cứ sàng lọc, người chịu trách nhiệm, kết quả xử lý, đánh giá bác sĩ và nhật ký kiểm toán. Chatbot trả lời có nguồn và hỗ trợ tiếp nhận thông tin, không tự kê đơn hoặc kết thúc đợt.

MVP đồ án dùng **một đội điều dưỡng chung** theo phân quyền vai trò (bỏ chia ca trực và bàn giao ca từng mục) và gắn trực tiếp `ma_bac_si_phu_trach` trên `care_episodes`. Việc chưa có người nhận vào danh sách chung, điều dưỡng nhận độc quyền (`nguoi_xu_ly_id`) để xử lý. Không phân bệnh nhân thành nhiều nhóm trong bản đầu; quyền vẫn kiểm tra theo vai trò và đợt theo dõi.

Dữ liệu nghiệp vụ cũ không cần chuyển. Kho tri thức vector cũ (`medical_knowledge_chunks`) giữ nguyên; bổ sung quản lý nguồn/phiên bản và liên kết khi triển khai.

## 2. Các nhóm dữ liệu và nguồn

| Nhóm | Nguồn | Dữ liệu chính | Điểm cần phân biệt |
|---|---|---|---|
| Định danh và đợt | Tài khoản, hồ sơ mô phỏng | Bệnh nhân, đợt theo dõi, bác sĩ phụ trách đợt | Vai trò khác phạm vi quyền; admin không mặc nhiên đọc hồ sơ. |
| Kế hoạch và đợt | Bác sĩ phụ trách đợt | Hướng dẫn, thuốc, lịch theo dõi, ngày dự kiến, quyết định gia hạn/kết thúc | Nháp khác đã duyệt; một đợt có nhiều phiên bản kế hoạch. |
| Lịch và nhắc | Kế hoạch đã duyệt | Quy tắc lặp (`khung_gio`/`thu_trong_tuan` JSONB), nhiệm vụ từng lần, thông báo trong ứng dụng và trạng thái phát hành | Nhiệm vụ khác thông báo đã phát hành; gửi lỗi khác bệnh nhân chưa thực hiện. |
| Tình trạng bệnh nhân | Biểu mẫu hoặc hội thoại | Phiếu định kỳ (`answers` JSONB chuẩn hóa), thuốc, triệu chứng (`findings` JSONB chuẩn hóa) | Tự khai khác xác minh; chưa đo (`CHUA_DO`) khác bình thường/`0`; giờ thực tế khác giờ ghi nhận. |
| Sàng lọc và xử lý | Bộ quy tắc được duyệt, điều dưỡng, bác sĩ | Đánh giá, nguồn cảnh báo, người xử lý, hướng dẫn tiếp theo, đánh giá bác sĩ, sự kiện hồ sơ | Nguy cơ lâm sàng khác ưu tiên việc; gửi chuyển khác có người nhận. |
| Kiến thức và hội thoại | Kho vector cũ, kế hoạch cá nhân, tin nhắn | Nguồn trích dẫn, phiên bản tài liệu, tóm tắt AI có `source_refs` | Được nhập kho khác được duyệt; tóm tắt AI khác quyết định chuyên môn. |
| Truy vết và thử lại | Hệ thống | Khóa chống trùng trên bảng gửi + `ma_bam_noi_dung`, lease sàng lọc, trạng thái phát hành `notifications`, nhật ký `audit_events` | Lưu thành công khác xử lý/gửi/đọc thành công. |

## 3. Luồng lập kế hoạch và phát hành nhiệm vụ

```mermaid
flowchart LR
    TN["Người có quyền tiếp nhận"] --> QT{"Có quyền tiếp nhận trong phạm vi bệnh nhân?"}
    QT -->|Không| TUCHOI["Từ chối và ghi nhật ký"]
    QT -->|Có| KHOITAO[("Giao dịch: đợt nháp + gắn bác sĩ phụ trách + audit")]
    KHOITAO --> BS["Bác sĩ nhập kế hoạch của đợt đã có"]
    BS --> QUYEN{"Đúng bác sĩ phụ trách đợt?"}
    QUYEN -->|Không| TUCHOI["Từ chối và ghi nhật ký"]
    QUYEN -->|Có| NHAP[("Đợt và kế hoạch nháp")]
    NHAP --> KIEMTRA{"Đủ nội dung và lịch hợp lệ?"}
    KIEMTRA -->|Chưa đủ| NHAP
    KIEMTRA -->|Đủ và bác sĩ xác nhận| DUYET[("Phiên bản đã duyệt + kích hoạt đợt")]
    DUYET --> TAOLICH["API / tiến trình sinh từng lần theo lịch (chống trùng theo khoa_lan_thuc_hien)"]
    TAOLICH --> NV[("Nhiệm vụ cụ thể")]
    TAOLICH -->|Lỗi| THULAI["Ghi lỗi và thử lại cùng khoa_lan_thuc_hien"]
    THULAI --> TAOLICH
    NV --> TB[("Thông báo dự kiến (CHO_PHAT_HANH)")]
    TB --> GUI["Phát hành trong ứng dụng"]
    GUI --> KQ[("Thông báo đã phát hành (DA_PHAT_HANH)")]
```

1. Tiếp nhận là quyền riêng: tạo đợt nháp `care_episodes` (gắn `ma_bac_si_phu_trach` và `nguoi_tao`) cùng `audit_events` (ghi rõ thao tác, người thực hiện, căn cứ trong `tom_tat_thay_doi`). Sau đó bác sĩ phụ trách mới nhập/sửa/duyệt kế hoạch. Không tự cấp quyền tiếp nhận cho mọi bác sĩ/admin.
2. Bác sĩ duyệt nội dung: lưu `plan_versions` (`DA_DUYET`) và kích hoạt đợt (`care_episodes.trang_thai = 'dang_theo_doi'`, `bat_dau_luc`, `ket_thuc_du_kien`) trong cùng một giao dịch.
3. Sinh nhiệm vụ dùng quy tắc đã duyệt trong `item_schedules` (`khung_gio jsonb` + `thu_trong_tuan jsonb` + ngày + múi giờ) thông qua API ngay sau duyệt hoặc job định kỳ `W01`. Mỗi lần dự kiến có khóa chống trùng `khoa_lan_thuc_hien`; thuốc `khi_can` không sinh nhiệm vụ cố định.
4. Tạo bản ghi `notifications` (`trang_thai_phat_hanh = CHO_PHAT_HANH`) cho từng lần nhắc nghiệp vụ. Thử phát hành lại vẫn cập nhật trực tiếp `so_lan_thu` và `loi_gan_nhat` trên bản ghi `notifications` đó (không cần bảng outbox).
5. MVP thông báo trong ứng dụng yêu cầu bệnh nhân có tài khoản hoạt động trước kích hoạt; hồ sơ tiếp nhận nháp có thể chưa có tài khoản. Giao diện thể hiện riêng “kế hoạch đã duyệt” và “thiết lập lịch đang xử lý/thất bại/hoàn tất”. Không báo hoàn tất khi mới lưu kế hoạch.

Khi thay kế hoạch, bác sĩ tạo bản mới. Các nhiệm vụ quá khứ và kết quả giữ nguyên; nhiệm vụ tương lai bị ảnh hưởng được hủy/thay có liên kết. Cùng một lần dùng qua hai phiên bản không được tồn tại hai nhiệm vụ chưa hủy. Lịch đã phát hành truy được về đúng phiên bản gốc. Trường ma_nhiem_vu_thay_the_moi nằm ở nhiệm vụ cũ đã hủy và trỏ nhiệm vụ mới. Hủy thông báo tương ứng chưa gửi; giữ lịch sử đã gửi.

## 4. Luồng gửi phiếu và báo triệu chứng

```mermaid
flowchart TB
    FORM["Phiếu theo dõi định kỳ"] --> KIEMTRA["Quyền, dữ liệu, mã chống trùng"]
    BAO["Báo triệu chứng bằng biểu mẫu"] --> KIEMTRA
    CHAT["Lời kể trong hội thoại"] --> TIN[("Lưu tin gốc")]
    TIN --> LAMRO["Xác định đợt hợp lệ; làm rõ khi cần"]
    LAMRO --> KIEMTRA
    KIEMTRA --> LUU[("Một giao dịch: dữ liệu + tác vụ sàng lọc screening_jobs")]
    LUU --> API["API thử xử lý ngay"]
    LUU --> W05["W05 phục hồi nếu chưa hoàn tất"]
    API --> CLAIM{"Cùng tác vụ: nhận lease và phiên sở hữu"}
    W05 --> CLAIM
    CLAIM -->|Đã thành công| CU["Đọc kết quả đã có"]
    CLAIM -->|Nhận được| DANHGIA["Chốt quy tắc và bản chụp; sàng lọc"]
    DANHGIA -->|Dấu hiệu nguy hiểm theo quy tắc| SONGSONG["Hai tác động độc lập"]
    SONGSONG --> KHAN["Hướng dẫn liên hệ y tế ngay, không chờ lưu"]
    SONGSONG --> CHUYEN["Chuyển hỗ trợ với khóa tác vụ duy nhất"]
    DANHGIA -->|Cần hỗ trợ khác| CHUYEN
    DANHGIA -->|Chưa đủ dữ liệu| GHI
    GHI -->|Đã chốt CHUA_DU_DU_LIEU| HOI["Hỏi thêm; phản hồi tạo báo cáo và tác vụ mới"]
    HOI --> TIN
    DANHGIA -->|Không cần chuyển| GHI
    CHUYEN --> GHI[("Giao dịch: kết quả + ánh xạ chuyển hỗ trợ/hồ sơ nếu có + trạng thái screening_jobs")]
    DANHGIA -->|Lỗi chuẩn bị hoặc xử lý| LOI["Lưu lỗi vào screening_jobs; thử lại cùng tác vụ"]
    GHI -->|Lỗi ghi giao dịch| LOI
    LOI --> W05
```

Hướng dẫn khẩn có thể được hiển thị ngay khi phát hiện dấu hiệu theo quy tắc được duyệt, kể cả trước khi hoàn tất biểu mẫu hoặc lưu máy chủ. Sơ đồ thể hiện đường lưu trữ và xử lý phía máy chủ; không biến việc lưu DB hay nhân viên nhận hồ sơ thành điều kiện chờ để hướng dẫn bệnh nhân.

### 4.1. Kiểm tra và lưu

- Người gửi phải là bệnh nhân của đợt. Phiếu gắn nhiệm vụ thì nhiệm vụ phải đúng đợt và gắn đúng `ma_ke_hoach_ngu_canh`.
- Câu trả lời check-in (`checkins.answers`) và dữ kiện triệu chứng (`symptom_reports.findings`) dùng JSONB được kiểm định nghiêm ngặt bằng Pydantic schema cố định cho hen. Trạng thái chưa trả lời, `CHUA_DO`, `KHONG_CO_THIET_BI` luôn tách biệt với số `0`, câu trả lời “không” hoặc chỉ số bình thường.
- Chống trùng kiểm tra trực tiếp qua `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung` ngay trên `checkins`, `medication_reports` và `symptom_reports` (thay cho bảng `submission_requests`). Cùng `khoa_chong_trung` và cùng hash nội dung trả về bản ghi cũ; khác hash trả lỗi xung đột. Quan sát mới phải tạo bản ghi mới, không âm thầm ghi đè.
- Báo triệu chứng trong chat lưu liên kết các tin nhắn gốc (`symptom_message_links`). Không bắt điền lại biểu mẫu nếu thông tin đã đủ. Câu hỏi kiến thức, giả định và phủ định không tự biến thành triệu chứng đang có.
- Thuốc tick trên phiếu dùng các khóa chống trùng riêng theo từng nhiệm vụ. Phiếu, các tick thuốc và `screening_jobs` được ghi cùng giao dịch: một mục lỗi thì rollback toàn bộ và báo rõ mục lỗi; gửi lại trả cùng kết quả. Không chép trạng thái thuốc vào `checkins.answers`. Sàng lọc sau commit có trạng thái riêng trên `screening_jobs`.

### 4.2. Sàng lọc và chuyển việc

Lần sàng lọc lưu nguồn và chốt một lần phiên bản quy tắc/bản chụp (`ban_chup_dau_vao`); một kết quả cuối cùng lưu ngay trên bản ghi `screening_jobs`; retry cập nhật bộ đếm `so_lan_thu` và `loi_gan_nhat`, không tạo bảng lần thử. Khóa `screen:{loai_nguon}:{ma_nguon}:{lan_danh_gia}` dùng chung API/W05. Lần đầu là 0; retry giữ mã, đánh giá lại có chủ đích hoặc báo cáo bổ sung có tác vụ mới. Không chọn lại quy tắc mới chỉ vì worker chạy muộn.

Nhận lease tăng phiên sở hữu (`phien_lease`); chỉ chủ lease còn hạn và đúng phiên được ghi. Giao dịch thành công gồm kết quả trên `screening_jobs`, ánh xạ `khoa_chuyen_ho_tro` trên `case_sources` → `care_cases`, và nguồn. Ràng buộc unique của `khoa_chuyen_ho_tro` mới ngăn tạo hai hồ sơ khác nhau; unique `(ma_ho_so, ma_phan_hoi/ma_bao_cao)` không thay cơ chế đó. Ghi chuyển thất bại làm rollback giao dịch kết quả, phiếu đã lưu vẫn giữ; hướng dẫn khẩn có thể đã hiển thị nhưng UI phải nói rõ chưa xác nhận chuyển thành công.

Lỗi trước khi có quy tắc/bản chụp hoặc lỗi khi thực thi đều ghi vào `loi_gan_nhat` và `so_lan_thu` của `screening_jobs`; chi tiết kỹ thuật ở telemetry. Không tạo một kết quả bình thường hoặc đánh giá thiếu căn cứ để che lỗi. Chi tiết hợp đồng ở [DB mục 9.1](DATABASE_DESIGN.md#91-ràng-buộc-nghiệp-vụ-và-giao-dịch-chính).

Retry chuyển hỗ trợ dùng cùng khóa được DB bảo đảm duy nhất và đọc hồ sơ kết quả đã commit. Việc hợp nhất các báo cáo khác nhau thành một vấn đề cần tiêu chí nghiệp vụ chưa chốt. Phiếu mới có vẻ tốt hơn không tự đóng hồ sơ cần nhân viên đánh giá. Bổ sung triệu chứng tạo bản kế tiếp cùng khoa_lan_bao, liên kết ma_bao_cao_truoc; không ghi đè dữ kiện đã dùng. Tin được lưu trước; có thể hỏi thêm trước/sau đánh giá, nhưng hướng dẫn khẩn không chờ làm rõ mọi câu hỏi. Sửa phiếu, phiếu ngoài lịch và báo bỏ liều vẫn chưa được bật chỉ vì cấu trúc có trường dự phòng.

## 5. Luồng thuốc và mất phản hồi

### 5.1. Xác nhận thuốc

```mermaid
flowchart LR
    NV[("Nhiệm vụ thuốc đúng ngày và giờ")] --> TICK["Bệnh nhân xác nhận, có thể muộn"]
    PRN[("Thuốc khi cần trong kế hoạch")] --> KHAI["Bệnh nhân tự ghi nhận lần dùng"]
    TICK --> XACNHAN[("Ghi nhận dùng thuốc")]
    KHAI --> XACNHAN
    XACNHAN --> LICHSU["Hiển thị lần dùng và thời điểm ghi nhận"]
```

Thuốc theo lịch trỏ nhiệm vụ; thuốc khi cần trỏ mục thuốc. Hai nguồn loại trừ nhau. Bệnh nhân tick ngày 29/11 cho lần sáng 28/11 thì vẫn gắn lần 28/11; giờ uống thực tế để trống nếu người bệnh không khai. Thiếu tick là chưa xác nhận, không tự là bỏ thuốc. Nếu sửa phản hồi, lưu bản kế tiếp và giữ bản trước.

### 5.2. Mất phản hồi

Tiến trình `W04` kiểm tra lịch theo dõi định kỳ, các phiếu đã nhận và trạng thái phát hành thông báo nhắc. Bỏ lỡ một lần được nhắc theo quy tắc; đạt ngưỡng mất phản hồi kéo dài mới tạo hồ sơ `care_cases` (`loai_viec = yeu_cau_lien_he`) đưa vào danh sách chung cho đội điều dưỡng. Ngưỡng và số lần nhắc chưa chốt.

Hồ sơ mất phản hồi lưu các nhiệm vụ bị lỡ qua `case_sources` (`ma_nhiem_vu`) và phiên bản bộ quy tắc vận hành; thông báo gắn qua nhiệm vụ. Không suy ra nguy cơ lâm sàng từ việc mất liên lạc; thiếu tick thuốc không kích hoạt luồng này. Nếu phát hành nhắc lỗi, nhân viên nhìn thấy trực tiếp trên `notifications` (`trang_thai_phat_hanh`, `so_lan_thu`, `loi_gan_nhat`) để phân biệt với người bệnh đã được phát hành/đọc thông báo (`phat_hanh_luc` / `da_doc_luc`) nhưng chưa phản hồi.

## 6. Luồng xử lý hồ sơ và đánh giá bác sĩ

```mermaid
flowchart TB
    HS[("Hồ sơ trong danh sách chung (CHO_NHAN)")] --> NHAN{"Điều dưỡng nhận độc quyền (nguoi_xu_ly_id)"}
    NHAN --> DD["Điều dưỡng liên hệ, hướng dẫn và ghi chú"]
    DD --> LICH[("Lịch sử xử lý (case_events)")]
    DD -->|Cần quyết định chuyên môn| BS["Chuyển bác sĩ phụ trách đợt (CHO_BAC_SI)"]
    BS --> RV[("Đánh giá bác sĩ (clinical_reviews)")]
    RV -->|Thay đổi điều trị| KH["Phiên bản kế hoạch mới được bác sĩ duyệt"]
    RV -->|Dặn dò tiếp theo| VIEC["Ghi hướng dẫn, hạn hoàn tất trên care_cases"]
    VIEC --> DD
    KH --> DD
    DD -->|Đủ điều kiện và có quyền| DONG[("Đóng hồ sơ (HOAN_TAT) + bằng chứng + case_events")]
```

Nhận hồ sơ dùng cập nhật có điều kiện theo `trang_thai = 'CHO_NHAN'` và `phien_ban_cap_nhat` (chưa có `nguoi_xu_ly_id`) để hai điều dưỡng không cùng nhận thành công. Bác sĩ phụ trách đợt tiếp nhận đánh giá chuyên môn (`clinical_reviews`) không làm điều dưỡng mất quyền điều phối hồ sơ. Gửi hướng dẫn đi khám chưa phải bệnh nhân đã đi khám; khi có việc tiếp theo, lưu rõ `huong_dan_tiep_theo`, `han_hoan_tat` và `bang_chung_hoan_tat` ngay trên `care_cases`. Mỗi hồ sơ có một người xử lý hiện tại; khi bác sĩ ký quyết định, có thể chỉnh sửa bằng bản `clinical_reviews` mới trỏ `ma_danh_gia_truoc` để giữ dấu vết bất biến.

> **Ghi chú phạm vi đồ án:** Luồng chia ca trực (`shifts`/`shift_members`), bàn giao từng mục khi đổi ca (`handover_items` / `UC-SH-01`) và giao nhiều việc con cho nhiều người (`followup_actions`) đã được hoãn sang **Hướng phát triển** để đội ngũ tập trung vào lõi sàng lọc, quy tắc an toàn và đánh giá bác sĩ.

## 7. Kết thúc đợt và tiếp nhận sau tái khám

Quản lý tái khám ở ngoài hệ thống: không lịch hẹn, đổi lịch, nhắc hẹn hoặc xác nhận đã khám. Sau tái khám, nếu cần chăm sóc tiếp: tiếp nhận → tạo đợt nháp mới cùng bệnh nhân, lý do `SAU_TAI_KHAM`, gắn `ma_bac_si_phu_trach` và `nguoi_tao` → bác sĩ lập/duyệt kế hoạch mới → kích hoạt theo luồng 3. Không tự mang thuốc hoặc baseline cũ sang. Việc tạo đợt mới không tự đóng đợt cũ; lịch sử cũ giữ nguyên.

**Kết thúc/gia hạn:** tới ngày dự kiến hoặc bác sĩ đánh giá sớm → tổng hợp diễn biến và việc mở → bác sĩ quyết định trực tiếp trên `care_episodes` (`ket_thuc_du_kien`, `ket_thuc_luc`, `nguoi_quyet_dinh`, `ly_do_quyet_dinh`) và ghi bản ghi bất biến vào `audit_events`. Gia hạn cập nhật `ket_thuc_du_kien` mới: lịch `theo_dot` được bác sĩ xác nhận có thể sinh bổ sung không trùng; lịch `han_rieng` giữ nguyên ngày kết thúc cũ, muốn kéo dài cần phiên bản kế hoạch mới được duyệt. Không tự gia hạn thuốc. Khi kết thúc đợt, lưu `case_events` đóng/hoàn tất cho các hồ sơ liên quan, giữ lịch sử cũ và hủy nhiệm vụ + thông báo chưa phát hành thuộc tương lai bị ngừng. Chuyển ngoài hệ thống chưa mặc nhiên được hỗ trợ.

Hết ngày dự kiến không tự đóng đợt. Kết thúc theo dõi không đồng nghĩa dừng thuốc. Hoạt động trong lúc chờ bác sĩ sau ngày dự kiến và quyền tương tác sau đóng đợt vẫn là điểm mở.

## 8. Luồng hỏi đáp có nguồn và giữ kho vector

```mermaid
flowchart LR
    HOI["Bệnh nhân gửi câu hỏi"] --> NGUCANH["Kiểm tra quyền và ngữ cảnh"]
    NGUCANH -->|Đang báo triệu chứng| TRIEUCHUNG["Luồng báo triệu chứng"]
    NGUCANH -->|Qua kiểm tra an toàn và policy| WL{"Kiến thức chung đủ whitelist?"}
    WL -->|Không hoặc phụ thuộc cá nhân| TIM["Tìm nguồn phù hợp"]
    WL -->|Có| L1["L1 Redis exact match"]
    L1 -->|MISS| L2["L2 pgvector, guard thực thể và NLI hai chiều"]
    L1 -->|Ứng viên HIT| RECHECK["Xác minh duyệt nguồn, hiệu lực, hash và Output Guard"]
    L2 -->|Ứng viên HIT| RECHECK
    L2 -->|MISS hoặc lỗi| TIM
    RECHECK -->|Không đạt hoặc không xác minh được| TIM
    RECHECK -->|Đạt| LUU[("Tin nhắn, citation và audit như lượt mới")]
    TL --> WB{"Đủ điều kiện write-back cô lập?"}
    WB -->|Có và nguồn vẫn hợp lệ| GHI_CACHE["Ghi L2 và L1, có TTL và phiên bản"]
    VEC[("Kho vector cũ giữ nguyên")] --> TIM
    DUYET[("Liên kết nguồn và phiên bản tài liệu được duyệt")] --> TIM
    KH[("Phiên bản kế hoạch cá nhân")] --> TIM
    TIM --> KIEMTRA{"Có căn cứ phù hợp?"}
    KIEMTRA -->|Có| TL["Trả lời trong phạm vi cho phép"]
    KIEMTRA -->|Thiếu hoặc mâu thuẫn| FALLBACK["Nói rõ, hỏi thêm hoặc chuyển hỗ trợ"]
    TL --> LUU
    FALLBACK --> LUU
```

Không coi mọi đoạn đã có embedding là nguồn được duyệt. Lớp Phiên bản tài liệu và Liên kết đoạn tri thức cho biết nguồn nào được dùng. Trích dẫn trỏ đúng bản kế hoạch hoặc đúng cặp tài liệu/đoạn, giữ bản nội dung đã dùng để nguồn cập nhật không sửa câu trả lời cũ.

ADR-001 áp dụng cho bản xây lại: Redis L1 và bảng `query_cache_entries` L2 pgvector mới (lưu danh sách nguồn ngay trong `source_snapshot jsonb`), mặc định tắt đến khi gate kiểm thử đạt. Cache chỉ kiến thức chung; triệu chứng, câu cá nhân hoặc chưa rõ bỏ qua cả hai tầng. Lỗi cache là MISS, không được bỏ kiểm tra nguồn/policy. Mỗi hit chạy Output Guard, kiểm tra `DA_DUYET`, hiệu lực, phiên duyệt và hash; kiểm tra lại trước phục vụ. Khi thu hồi tài liệu/đoạn tri thức: tăng `phien_duyet`, cập nhật dấu thời gian `vo_hieu_luc` (`timestamptz`) trực tiếp trên `query_cache_entries` theo `source_snapshot` và xóa Redis L1 đồng bộ ngay trong API (kèm `W08` dọn định kỳ nếu xóa Redis lỗi); kiểm tra đồng bộ khi đọc vẫn chặn hit cũ tức thì. Write-back kiểm tra lại nguồn và chỉ dùng câu trả lời sinh trong ngữ cảnh cô lập, không có hồ sơ/kế hoạch/lịch sử riêng. Không tự sửa kho vector cũ để chứa cache.

Tin hỏi kiến thức có thể chưa có kế hoạch; chuyển hỗ trợ lâm sàng phải xác định được đợt hợp lệ theo quyền, không tự chọn đợt hoặc cho FK NULL. Phạm vi trước tham gia/sau kết thúc chưa chốt.

Bản tóm tắt AI (`ai_summaries`) lưu danh sách mã phiếu, tin nhắn, kết quả sàng lọc và sự kiện đã dùng ngay trong `source_refs jsonb`. Nhân viên kiểm tra trước khi dùng cho đánh giá/quyết định; giữ `noi_dung_ai` và `noi_dung_da_kiem_tra` riêng. Không biến bản tóm tắt thành nguồn sự thật thay dữ liệu gốc.

## 9. Đối chiếu với bản cũ và cách kiểm tra thiết kế

| Thành phần | Đã thấy trong mã nguồn cũ | Thiết kế mục tiêu (28 bảng MVP đồ án) |
|---|---|---|
| Hồ sơ và quyền | Hồ sơ JSON, tài khoản ba vai trò, phân công điều dưỡng trực tiếp | Bảng `patients`, bốn vai trò, một đội điều dưỡng chung và bác sĩ phụ trách trên `care_episodes`. |
| Kế hoạch và lịch | Kế hoạch bật/tắt, reminder có trạng thái | Đợt riêng, kế hoạch phiên bản bất biến, lịch JSONB trên `item_schedules`, từng nhiệm vụ và trạng thái phát hành `notifications`. |
| Phiếu và thuốc | Chỉ số/câu trả lời và thuốc gắn phiếu hoặc reminder | Phiếu/báo cáo dùng `answers`/`findings` JSONB chuẩn hóa Pydantic; xác nhận thuốc độc lập, đúng lần dùng. |
| Cảnh báo | Ticket nhận/đóng, một số quy tắc tự đóng hoặc ngưỡng cố định | `care_cases`, `case_events`, nhận độc quyền, hướng dẫn tiếp theo, đánh giá bác sĩ (`clinical_reviews`). |
| RAG & Cache | Có kho vector, hội thoại, trích dẫn, guardrails | Giữ `medical_knowledge_chunks`; thêm `knowledge_releases`, `knowledge_chunk_links` và Two-Layer Cache (`query_cache_entries` + Redis). |
| Audit và chống trùng | Có nhật ký và outbox | `audit_events`, `UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung` trên bảng gửi dữ liệu, lease trên `screening_jobs` và trạng thái phát hành trên `notifications`. |

Đối chiếu trên dựa trên mã nguồn đã đọc, không phải kết quả khảo sát DB đang chạy. Các tình huống dùng để duyệt thiết kế: tick bù đúng ngày, hai người cùng nhận việc, đổi kế hoạch không mất lịch sử, phát hành nhắc lỗi, hồ sơ chờ bác sĩ đánh giá, tiếp nhận sau tái khám thành đợt mới không mất việc cũ, hết ngày dự kiến chưa có quyết định, citation vẫn truy được nguồn cũ. Kiểm thử chương trình và DB sẽ thực hiện khi người dùng yêu cầu triển khai.

Quyền tiếp nhận, các ngưỡng chuyên môn và chính sách sau kết thúc vẫn cần chốt; các cơ chế dữ liệu đã chốt được mô tả ở đây và trong thiết kế DB 28 bảng.

## Quan sát AI bằng Langfuse

A09/A12–A16 gửi trace đã lọc định danh bất đồng bộ tới Langfuse. Lưu tin nhắn, citation, tóm tắt đã dùng và audit nghiệp vụ trong DB trước khi coi nghiệp vụ hoàn tất; `ai_trace_id` chỉ giúp tra cứu. Lỗi Langfuse không rollback nghiệp vụ. Cache hit vẫn có trace riêng của lượt hiện tại. Không gửi toàn bộ hồ sơ mặc định; xem [DB mục 9.1](DATABASE_DESIGN.md#91-ràng-buộc-nghiệp-vụ-và-giao-dịch-chính).
