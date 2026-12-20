# 03 — Use cases và quy tắc nghiệp vụ

> Cập nhật đã chốt ngày 29/11/2026 (bản 18 bảng MVP Đồ án): giữ **một đội điều dưỡng chung** và **bác sĩ phụ trách trực tiếp trên đợt theo dõi (`care_episodes`)**. Quản lý ca trực 24/7 và bàn giao ca (`UC-SH-01` / `F-11`) được hoãn sang **Hướng phát triển sau đồ án**. `UC-FU-01` (`F-13`) được đưa lại ở mức lịch hẹn và nhắc hẹn (09/12/2026). Quyền dựa trên vai trò và phạm vi đợt theo dõi.

Trạng thái: đặc tả nghiệp vụ mục tiêu cho bản xây lại (10 use case MVP đồ án); giữ mã use case để truy vết. Quyền và quy tắc dưới đây mô tả hành vi cần đạt, không khẳng định code hiện tại đã thực thi đầy đủ.

## Vai trò và quyền mục tiêu

| Hành động | Bệnh nhân | Điều dưỡng | Bác sĩ | Quản trị viên |
|---|---|---|---|---|
| Xem kế hoạch và diễn biến | Của mình | Trong đội chăm sóc chung | Trong phạm vi đợt phụ trách | Không mặc định |
| Check-in, báo triệu chứng, xác nhận thuốc | Của mình | Không khai thay trong use case này | Không khai thay trong use case này | Không |
| Hỏi chatbot về kế hoạch cá nhân | Của mình | Chat dành cho nhân viên chưa đặc tả | Chat dành cho nhân viên chưa đặc tả | Không mặc định |
| Lập, xác nhận và đổi kế hoạch điều trị | Không | Không | Có, đúng bác sĩ phụ trách đợt | Không |
| Nhận, liên hệ và xử lý cảnh báo | Xem phản hồi liên quan mình | Có (danh sách chung, nhận độc quyền) | Đánh giá trường hợp được chuyển | Không |
| Chuyển trường hợp cần bác sĩ | Không | Có | Theo quy trình chuyên môn (quyết định trên `care_cases`) | Không |
| Kết thúc/gia hạn đợt theo dõi | Không | Hỗ trợ rà soát | Có (bác sĩ phụ trách đợt) | Không |
| Đặt, đổi, hủy lịch tái khám | Xem lịch và nhận nhắc của mình | Xem | Có (bác sĩ phụ trách đợt) | Không |
| Quản lý tài khoản và cấp quyền | Không | Không | Không | Có |
| Duyệt nguồn RAG và bộ quy tắc | Không | Chưa chốt người có quyền | Chưa chốt người có quyền | Chưa chốt người có quyền |

Chỉ có bốn vai trò (`benh_nhan`, `dieu_duong`, `bac_si`, `quan_tri_vien`). Bàn giao khi đổi ca và phân công lại trong ca trực đã hoãn sang Hướng phát triển. Backend phải kiểm tra quyền trên từng yêu cầu, không chỉ ẩn thao tác ở giao diện. Quản trị viên không mặc nhiên được đọc mọi hội thoại/hồ sơ hoặc thực hiện quyết định chuyên môn. Quyền đóng từng mức cảnh báo giữa điều dưỡng và bác sĩ phụ trách còn cần chốt.

## Business rules

| ID | Quy tắc |
|---|---|
| BR-01 | Bản đầu theo dõi hen sau xuất viện bằng dữ liệu mô phỏng; chưa sử dụng hồ sơ bệnh nhân thật. |
| BR-02 | Kế hoạch chỉ hoạt động sau khi bác sĩ có quyền xác nhận; bản nháp chưa phát sinh lịch nhắc hoạt động. |
| BR-03 | Thay đổi kế hoạch tạo phiên bản mới, giữ lịch sử và cập nhật nhiệm vụ tương lai; AI và điều dưỡng không tự đổi thuốc. |
| BR-04 | Thời gian và tần suất theo dõi lấy từ kế hoạch; không cố định 14 ngày cho mọi bệnh nhân. |
| BR-05 | Check-in dùng form; không mặc định số đo, câu trả lời hoặc trạng thái đã dùng thuốc. |
| BR-06 | Chưa đo/chưa khai khác với bình thường hoặc xác nhận không có triệu chứng; không tự thay thiếu dữ liệu bằng giá trị giả định. |
| BR-07 | Nhắc thuốc theo lịch, độc lập với check-in; thuốc dùng khi cần không tự biến thành lịch dùng cố định. |
| BR-08 | Thiếu tick chỉ là chưa xác nhận; không tạo cảnh báo bỏ thuốc chỉ vì thiếu tick. Cho tick bù đúng nhiệm vụ/ngày, lưu thời điểm xác nhận riêng; tick bù không phải dùng bù thuốc. |
| BR-09 | Bỏ lỡ một check-in được nhắc tự động; mất phản hồi kéo dài mới tạo yêu cầu liên hệ theo ngưỡng cần chốt. Không tự gán nguy cơ lâm sàng từ việc mất liên lạc. |
| BR-10 | Báo triệu chứng bằng form hoặc chat dùng chung luồng sàng lọc; không bắt điền lại khi thông tin đã đủ, không tự tính hoàn thành check-in. |
| BR-11 | Câu hỏi kiến thức, giả định hoặc phủ định không mặc định là triệu chứng hiện tại. Khi chưa rõ phải làm rõ theo quy tắc an toàn được duyệt. |
| BR-12 | Sàng lọc theo quy tắc chuyên môn được duyệt; AI không chẩn đoán hoặc tự điều chỉnh điều trị. |
| BR-13 | Dấu hiệu nguy hiểm theo quy tắc hiển thị hướng dẫn liên hệ y tế/cấp cứu ngay, không chờ hoàn thành phiếu hoặc có người nhận cảnh báo. |
| BR-14 | Chat trả lời từ kế hoạch hiện hành và nguồn được duyệt; thiếu căn cứ thì nói rõ, mâu thuẫn thì chuyển hỗ trợ, không tự suy đoán. |
| BR-15 | Cảnh báo có mức ưu tiên, lý do, dữ liệu gốc và trách nhiệm xử lý; nhận đồng thời chỉ một người thành công. Quyền đóng theo mức cần chốt. |
| BR-16 | MVP đồ án dùng một đội điều dưỡng chung (nhận việc độc quyền qua `nguoi_xu_ly_id`), không tách ca trực hay loại điều dưỡng phụ. |
| BR-17 | Trường hợp chuyển bác sĩ (`CHO_BAC_SI`) vẫn giữ nguyên điều dưỡng điều phối và tiếp tục được theo dõi; ghi rõ hướng dẫn và bằng chứng hoàn tất trên `care_cases`. *(Bàn giao ca `UC-SH-01` hoãn sang Hướng phát triển.)* |
| BR-18 | Check-in mới có vẻ tốt hơn không tự đóng cảnh báo đang cần đánh giá; không liên hệ được cũng không phải lý do tự động đóng. |
| BR-19 | Mỗi đợt có tối đa một lịch tái khám sắp tới, chỉ bác sĩ phụ trách đặt/đổi/hủy; lịch phải ở tương lai; đổi lịch đã có hoặc hủy lịch cần lý do và ghi `care_events`. Đổi/hủy thì bỏ các nhắc hẹn chưa gửi của lịch cũ. Hệ thống không xác nhận bệnh nhân đã đi khám. Sau tái khám, tiếp nhận chỉ định theo dõi tiếp bằng đợt nháp mới và kế hoạch mới; bác sĩ duyệt trước kích hoạt. Không tự đóng đợt cũ hoặc sao chép chỉ định. |
| BR-20 | Bác sĩ xác nhận kết thúc hoặc gia hạn; không tự đóng khi hết ngày/thiếu dữ liệu. Kết thúc theo dõi không đồng nghĩa ngừng thuốc. |
| BR-21 | Tóm tắt AI giữ nguồn (`source_refs`) và phân biệt tự khai/đã xác nhận; nhân viên y tế kiểm tra trước khi dùng cho quyết định lâm sàng. |
| BR-22 | Gửi lại do lỗi không tạo trùng (`UNIQUE (nguoi_gui, khoa_chong_trung)` + `ma_bam_noi_dung`); phân biệt đã lưu, đã phát hành thông báo, đã nhận và hoàn tất. Lỗi phát hành không được quy thành bệnh nhân không tuân thủ. |
| BR-23 | Quyền theo bệnh nhân/vai trò/đợt theo dõi; mọi hành động quan trọng lưu người thực hiện, thời điểm, lý do và phiên bản liên quan trong `care_events`. |
| BR-24 | Thời gian hiển thị theo Asia/Ho_Chi_Minh; giữ lịch sử khi sửa kế hoạch, cập nhật phản hồi hoặc kết thúc đợt. |

## Sơ đồ tổng thể

```mermaid
flowchart LR
    P["Bệnh nhân"] --> CI["UC-CI-01 Check-in"]
    P --> RM["UC-RM-01 Ghi nhận thuốc"]
    P --> SY["UC-SY-01 Báo triệu chứng"]
    P --> QA["UC-QA-01 Hỏi đáp"]
    D["Bác sĩ phụ trách"] --> CP["UC-CP-01 Lập kế hoạch"]
    D --> DR["UC-DR-01 Đánh giá và quyết định"]
    D --> EP["UC-EP-01 Kết thúc hoặc gia hạn"]
    D --> FU["UC-FU-01 Lịch tái khám"]
    FU -->|"Nhắc trước 3 ngày, 1 ngày, 2 giờ"| P
    N["Đội điều dưỡng chung"] --> AL["UC-AL-01 Xử lý cảnh báo"]
    N --> NR["UC-NR-01 Liên hệ khi mất phản hồi"]
    CP --> TASK["Nhiệm vụ theo kế hoạch"]
    TASK --> CI
    TASK --> RM
    TASK --> NR
    QA -->|"Đang báo triệu chứng"| SY
    CI --> SCREEN["Sàng lọc theo quy tắc"]
    SY --> SCREEN
    SCREEN -->|"Cần nhân viên y tế"| AL
    SCREEN -->|"Dấu hiệu nguy hiểm"| URGENT["Hướng dẫn liên hệ y tế ngay"]
    AL -->|"Cần quyết định chuyên môn"| DR
    DR -->|"Đổi kế hoạch nếu cần"| CP
    A["Quản trị viên"] --> ACCESS["Tài khoản và quyền; chưa đặc tả UC riêng"]
```

Đây là sơ đồ liên kết chức năng, không phải thứ tự bắt buộc của mọi tương tác. Hướng dẫn khẩn cho bệnh nhân không phụ thuộc luồng điều dưỡng tiếp nhận.

## Đặc tả

### UC-CP-01 — Lập và kích hoạt kế hoạch

**Tác nhân:** bác sĩ có quyền đối với bệnh nhân. **Tiền điều kiện:** có hồ sơ mô phỏng.

**Dữ liệu:** đợt xuất viện và thời gian theo dõi; tóm tắt điều trị và lưu ý liên quan; thuốc, liều, đơn vị, đường dùng, lịch/điều kiện dùng; hướng dẫn chăm sóc; nội dung và lịch check-in; chỉ số chuẩn cá nhân nếu áp dụng; kế hoạch hành động; phân công nhân viên chăm sóc.

**Luồng chính:** chọn bệnh nhân → tạo đợt → nhập/chỉnh mẫu → lưu nháp → kiểm tra dữ liệu và lịch dự kiến → bác sĩ xác nhận → lưu phiên bản → tạo nhiệm vụ và thông báo bệnh nhân.

**Thuốc:** mỗi thuốc có ngày bắt đầu và ngày kết thúc (`tu_ngay`, `den_ngay`); để trống ngày kết thúc nghĩa là dùng suốt đợt. Thuốc uống đợt ngắn (ví dụ Prednisolone 5 ngày sau cơn kịch phát) ghi ngày kết thúc để hệ thống ngừng nhắc. Ngày kết thúc trước ngày bắt đầu bị từ chối. Lúc xuất viện, bác sĩ có thể đặt luôn lịch tái khám (UC-FU-01).

**Ngoại lệ:** thiếu dữ liệu thì giữ nháp; không tự điền chỉ số chuẩn giả định; tạo lịch lỗi phải hiển thị chưa hoàn tất và cho thử lại không tạo trùng. Đề xuất bản đầu chỉ có một đợt hoạt động trên một bệnh nhân, cần chốt trước triển khai.

**Nghiệm thu:** nháp không sinh nhắc hoạt động; mỗi nhiệm vụ truy về phiên bản kế hoạch; thay đổi giữ lịch sử cũ, cập nhật nhiệm vụ tương lai; phân biệt thuốc theo giờ với thuốc dùng khi cần.

**Hậu điều kiện:** Kế hoạch có phiên bản được bác sĩ xác nhận; đợt theo dõi và nhân viên phụ trách được xác định; nhiệm vụ được tạo hoặc báo rõ thiết lập chưa hoàn tất.

**Biến thể tiếp nhận sau tái khám:** dùng cùng luồng UC-CP-01, tạo đợt nháp mới cho bệnh nhân đã có với lý do `SAU_TAI_KHAM`; gắn `ma_bac_si_phu_trach` và duyệt kế hoạch mới. Kết thúc/xử lý xong việc đợt cũ theo UC-EP-01, không tự hoàn tất. Lịch hẹn của lần tái khám kế tiếp đặt theo UC-FU-01; không có phiếu xác nhận đi khám.

### UC-CI-01 — Thực hiện check-in

**Tác nhân:** bệnh nhân. **Tiền điều kiện:** có kế hoạch đang hoạt động.

**Dữ liệu:** PEF/SpO₂ nếu đo được; triệu chứng; lượng sử dụng thuốc cắt cơn theo câu hỏi được duyệt; xác nhận nhiệm vụ thuốc; mô tả thêm tùy chọn. Chưa đo và chưa trả lời phải phân biệt với kết quả bình thường hoặc “không”.

**Luồng chính:** mở form → nhập → kiểm tra dữ liệu → gửi → lưu thời điểm và phiên bản kế hoạch → sàng lọc → hiển thị kết quả → tạo/cập nhật cảnh báo khi cần.

**Ngoại lệ:** không có thiết bị thì ghi thiếu dữ liệu; dấu hiệu nguy hiểm theo quy tắc phải hiển thị hướng dẫn ngay, không chờ điền xong hoặc điều dưỡng nhận; lỗi lưu giữ nội dung và báo chưa gửi; thử lại không tạo trùng. Dữ liệu mới được ghi thành lần theo dõi mới, không âm thầm ghi đè lịch sử.

**Nghiệm thu:** không mặc định số đo hoặc đã dùng thuốc; cảnh báo truy được về phiếu; phân biệt lưu thành công với chuyển cảnh báo thành công; check-in mới không tự đóng cảnh báo cần nhân viên y tế đánh giá.

**Hậu điều kiện:** Phiếu được lưu đúng bệnh nhân/đợt theo dõi, có thời điểm và kết quả sàng lọc; cảnh báo được tạo/cập nhật nếu cần hoặc ghi rõ lỗi chuyển.

### UC-RM-01 — Nhắc và ghi nhận dùng thuốc

**Tác nhân:** bệnh nhân; hệ thống kích hoạt lịch. **Tiền điều kiện:** có nhiệm vụ từ kế hoạch hiệu lực.

**Luồng chính:** đến lịch → thông báo nội dung đã được bác sĩ xác nhận → bệnh nhân xác nhận → lưu đúng nhiệm vụ → hiển thị lịch sử.

**Quy tắc đã điều chỉnh theo người dùng:** thiếu tick chỉ là chưa xác nhận; không tạo cảnh báo bỏ thuốc chỉ vì thiếu tick. Cho tick bù ngày trước, lưu thời điểm xác nhận và lần dùng được xác nhận riêng biệt. Tick bù không phải dùng bù thuốc. Nhắc thuốc không phụ thuộc đã check-in hay chưa.

**Nghiệm thu:** xác nhận từ check-in hoặc thông báo cập nhật cùng một nhiệm vụ; không tạo lần dùng trùng; kế hoạch mới ngừng nhắc mục đã hết hiệu lực; ngoài khoảng `tu_ngay`/`den_ngay` của thuốc thì không nhắc và không nhận ghi liều; lỗi gửi thông báo không bị tính là bệnh nhân không tuân thủ. Hành động chủ động báo bỏ liều và nhắc lại sau là chi tiết giao diện chưa chốt.

**Hậu điều kiện:** Phản hồi gắn đúng lần dùng thuốc, giữ được ngày/lần dùng và thời điểm xác nhận thực tế.

### UC-NR-01 — Theo dõi mất phản hồi

**Tác nhân:** hệ thống và đội điều dưỡng chung.

**Luồng chính:** bỏ lỡ check-in → nhắc tự động → nếu đạt ngưỡng mất phản hồi kéo dài thì tạo yêu cầu liên hệ → điều dưỡng nhận, tìm nguyên nhân, hỗ trợ hoặc chuyển bác sĩ khi cần → ghi nhận kết quả.

**Nghiệm thu:** bỏ lỡ một lần chưa tự chuyển điều dưỡng; thiếu tick thuốc không kích hoạt luồng này; yêu cầu kèm lần phản hồi gần nhất và lịch sử nhắc; mất liên lạc không tự được phân loại là dấu hiệu bệnh nặng. Ngưỡng, số lần nhắc và cách xử lý liên hệ thất bại chưa chốt.

**Hậu điều kiện:** Yêu cầu liên hệ có kết quả hoặc bước tiếp theo với người chịu trách nhiệm; không tự kết luận tình trạng lâm sàng từ việc mất phản hồi.

### UC-SY-01 — Chủ động báo triệu chứng

**Tác nhân:** bệnh nhân. **Kênh:** form báo nhanh hoặc chat.

**Luồng form:** chọn triệu chứng, thời điểm, tình trạng hiện tại, bổ sung chỉ số nếu có → gửi.

**Luồng chat:** kể tình trạng → trích xuất thông tin → chỉ hỏi thêm điểm cần thiết → lưu báo cáo có liên kết tin nhắn gốc. Câu hỏi kiến thức và phát biểu phủ định không mặc định là đang có triệu chứng.

**Luồng chung:** sàng lọc theo quy tắc → hướng dẫn phù hợp → chuyển đội điều dưỡng nếu cần → hiển thị trạng thái tiếp nhận. Phát hiện dấu hiệu nguy hiểm thì hướng dẫn liên hệ y tế/cấp cứu ngay, không kéo dài hỏi đáp.

**Nghiệm thu:** không bắt điền lại form; không yêu cầu thiết bị mới được báo; giữ nội dung gốc; không tự tính hoàn thành check-in; diễn biến cùng vấn đề được gắn vào trường hợp liên quan, tránh tạo cảnh báo trùng. Tiêu chí xác định “cùng vấn đề” cần thiết kế tiếp.

**Hậu điều kiện:** Báo cáo được lưu cùng dữ liệu gốc/kênh gửi; kết quả sàng lọc và trạng thái chuyển hỗ trợ có thể truy vết.

### UC-QA-01 — Hỏi đáp với AI

**Tác nhân:** bệnh nhân. **Nguồn:** kế hoạch hiện hành và tài liệu chăm sóc được duyệt.

**Luồng chính:** gửi câu hỏi → kiểm tra tình huống cần sàng lọc → tìm căn cứ → trả lời dễ hiểu có nguồn → lưu hội thoại. Nếu đang báo triệu chứng thì tiếp tục UC-SY-01 ngay trong chat.

**Ngoại lệ:** thiếu căn cứ thì nói rõ; cần hỗ trợ thì chuyển nhân viên y tế; chưa rõ thì hỏi thêm; mâu thuẫn giữa tài liệu và kế hoạch không được tự giải quyết bằng cách đổi điều trị.

**Nghiệm thu:** không bịa, chẩn đoán hoặc đổi thuốc; nguồn phải hỗ trợ nội dung; dùng đúng dữ liệu được phép truy cập; không chuyển mọi câu hỏi thông thường thành công việc của điều dưỡng.

**Hậu điều kiện:** Cuộc trao đổi được lưu trong phạm vi quyền; có trả lời có nguồn, yêu cầu làm rõ hoặc chuyển luồng phù hợp.

### UC-AL-01 — Điều dưỡng xử lý cảnh báo

**Tác nhân:** điều dưỡng trong đội chăm sóc chung.

**Luồng chính:** xem danh sách ưu tiên → xem lý do, dữ liệu gốc, kế hoạch, diễn biến và tóm tắt AI → nhận xử lý độc quyền (`nguoi_xu_ly_id`) → liên hệ/làm rõ → hỗ trợ, ghi hướng dẫn tiếp theo hoặc chuyển bác sĩ phụ trách → ghi nhận bằng chứng/kết quả → đóng khi đủ điều kiện.

**Trạng thái hồ sơ (`care_cases`):** `CHO_NHAN` (chờ tiếp nhận), `DANG_XU_LY`, `CHO_BAC_SI`, `HOAN_TAT`.

**Ngoại lệ:** nhận đồng thời chỉ một người thành công (cập nhật có điều kiện theo `trang_thai = 'CHO_NHAN'` và `phien_ban_cap_nhat`); không liên hệ được phải ghi nhận và chuyển bước theo quy trình, không tự đóng; dữ liệu mới cập nhật nguồn/diễn biến.

**Nghiệm thu:** có người chịu trách nhiệm (`nguoi_xu_ly_id`) hoặc trạng thái chờ bác sĩ rõ ràng; chuyển bác sĩ không làm mất trường hợp khỏi theo dõi; đóng phải có kết quả và lý do (`case_events`); điều dưỡng không sửa đơn thuốc. Quyền đóng theo mức cảnh báo và thời hạn phản hồi cần chốt.

**Hậu điều kiện:** Cảnh báo có kết quả hoàn tất hoặc trạng thái mở/chờ bác sĩ cùng trách nhiệm và hướng dẫn tiếp theo rõ ràng.

### UC-DR-01 — Bác sĩ đánh giá trường hợp được chuyển

**Tác nhân:** bác sĩ phụ trách đợt. **Đầu vào:** lý do chuyển, diễn biến và việc điều dưỡng đã làm.

**Luồng chính:** mở trường hợp `CHO_BAC_SI` → xem thông tin gốc/tóm tắt → yêu cầu bổ sung nếu cần → ghi quyết định trên `care_cases` → xác nhận phiên bản kế hoạch mới nếu có thay đổi → ghi hướng dẫn/hạn hoàn tất trên `care_cases` → hoàn tất khi đủ điều kiện.

**Ngoại lệ:** thiếu dữ liệu giữ mở và chỉ rõ cần bổ sung; đính chính quyết định đã ký ghi đè quyết định và lưu bản cũ trong `care_events`; sửa đồng thời phải phát hiện xung đột phiên bản kế hoạch.

**Nghiệm thu:** mọi quyết định truy được bác sĩ và thời điểm; chỉ bác sĩ xác nhận thay đổi điều trị; phân biệt đã gửi, đã xác nhận và đã thực hiện; yêu cầu đi khám/cấp cứu không được coi là đã hoàn tất chỉ vì gửi thông báo.

**Hậu điều kiện:** Quyết định được lưu với bác sĩ và thời điểm; thay đổi kế hoạch có phiên bản; công việc tiếp theo và hạn hoàn tất được ghi rõ trên hồ sơ.

### UC-EP-01 — Kết thúc hoặc gia hạn đợt theo dõi

**Tác nhân:** bác sĩ phụ trách đợt; điều dưỡng hỗ trợ rà soát.

**Luồng chính:** đến hạn dự kiến hoặc bác sĩ đánh giá sớm → tổng hợp diễn biến và công việc mở → bác sĩ xem xét → cập nhật kết thúc/gia hạn và lý do trực tiếp trên `care_episodes` (kèm bản ghi `care_events`) → thông báo bệnh nhân → đóng các hồ sơ liên quan hoặc cập nhật nhiệm vụ tương lai.

**Nghiệm thu:** không tự đóng vì hết ngày hoặc thiếu dữ liệu; cảnh báo mở phải được xử lý hoặc đóng có lý do trước khi kết thúc; lịch sử được giữ; kết thúc theo dõi không đồng nghĩa ngừng thuốc; gia hạn không tạo nhiệm vụ trùng.

**Chưa chốt:** lịch theo dõi hoạt động thế nào trong khoảng chờ bác sĩ đánh giá sau ngày kết thúc dự kiến; quyền hỏi đáp và báo triệu chứng sau khi đợt đã đóng.

**Hậu điều kiện:** Đợt theo dõi được kết thúc/gia hạn có lý do và bác sĩ xác nhận, lịch sử được giữ và nhiệm vụ tương lai được cập nhật.

### UC-FU-01 — Đặt lịch và nhắc tái khám

**Tác nhân:** bác sĩ phụ trách đợt; bệnh nhân nhận nhắc; hệ thống (W01) sinh nhắc. **Tiền điều kiện:** đợt chưa kết thúc.

**Dữ liệu:** thời điểm tái khám, nơi khám, dặn dò (ví dụ mang theo sổ PEF). Lưu trên `care_episodes` (`tai_kham_luc`, `noi_tai_kham`, `ghi_chu_tai_kham`).

**Luồng chính:** bác sĩ đặt lịch lúc xuất viện hoặc trong danh sách đợt phụ trách → hệ thống kiểm tra lịch ở tương lai → lưu và ghi `care_events(DAT_LICH_TAI_KHAM)` → bệnh nhân thấy lịch ở trang tổng quan → W01 tạo nhắc trước 3 ngày, 1 ngày và 2 giờ → bệnh nhân bấm "Đã biết".

**Biến thể:** đổi lịch (cần lý do) bỏ các nhắc chưa gửi của lịch cũ, W01 sinh nhắc theo lịch mới; hủy lịch (cần lý do) ghi `care_events(HUY_LICH_TAI_KHAM)`. Kết thúc đợt hủy mọi nhắc chưa gửi.

**Ngoại lệ:** lịch ở quá khứ bị từ chối; người không phải bác sĩ phụ trách bị từ chối; mốc nhắc đã qua lúc đặt lịch thì bỏ qua mốc đó.

**Nghiệm thu:** chạy W01 nhiều lần không tạo nhắc trùng; đổi lịch A → B → A vẫn sinh lại nhắc của A; nhắc tái khám không bị tính quá hạn như nhắc thuốc.

**Hậu điều kiện:** đợt có một lịch tái khám hiện hành (hoặc không có), lịch sử đặt/đổi/hủy nằm trong `care_events`.

**Ngoài phạm vi:** xác nhận đã đi khám, kết quả khám, nhiều lịch hẹn song song, đồng bộ với lịch của bệnh viện.

## Điểm chưa chốt và phạm vi đặc tả tiếp theo

Quyền đóng từng mức cảnh báo, thời hạn phản hồi, ngưỡng mất liên lạc, số đợt hoạt động đồng thời và quản trị nguồn/rule còn mở. Danh sách chi tiết nằm trong [Scope](01-SCOPE.md#các-điểm-cần-chốt-trước-triển-khai). Không tự coi các ngưỡng của code cũ là yêu cầu đã duyệt.

**10 use case** ở trên bao phủ quy trình chăm sóc MVP đồ án (tương ứng DB 18 bảng); quản trị tài khoản và duyệt nguồn/rule cần đặc tả riêng. **`UC-SH-01` (Bàn giao ca)** đã hoãn khỏi phạm vi MVP đồ án; giữ nguyên mã các use case còn lại để không đổi ID. Thiết kế DB nằm trong [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

Tham chiếu: [Scope](01-SCOPE.md), [Features và đối chiếu hiện trạng](02-FEATURES.md).
