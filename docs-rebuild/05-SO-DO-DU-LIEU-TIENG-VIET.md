# Bản thiết kế cơ sở dữ liệu bằng tiếng Việt

> Bản phác thảo trước chuẩn hóa. Để kiểm tra thiết kế hiện tại, đọc [DATABASE_DESIGN.md](DATABASE_DESIGN.md) và [DATA_FLOW.md](DATA_FLOW.md). Các trường và quan hệ có thay đổi sau chuẩn hóa; không dùng bản này làm đặc tả triển khai.

Bản để kiểm tra nghiệp vụ, ngày 29/11/2026. Đối chiếu với [thiết kế chi tiết](04-DATABASE-DESIGN.md) và [11 tình huống sử dụng](03-USE_CASES.md).

Đây là cách trình bày bằng tiếng Việt của mô hình đã đề xuất, chưa phải thiết kế được duyệt để triển khai. Dữ liệu nghiệp vụ sẽ xây mới; **giữ kho tri thức vector cũ**. Các tên bảng tiếng Việt dưới đây dùng để đọc và thảo luận, không quyết định tên bảng trong mã nguồn sau này.

## Cách đọc

- **Bảng** lưu một loại thông tin; mỗi dòng là một bản ghi, ví dụ một bệnh nhân hoặc một lần dùng thuốc.
- **Mã** phân biệt các bản ghi. “Mã bệnh nhân” trong bảng đợt theo dõi là liên kết về bệnh nhân đó.
- **Một–nhiều:** một bệnh nhân có thể có nhiều đợt theo dõi, mỗi đợt thuộc một bệnh nhân.
- Trong sơ đồ: `||` là đúng một; `o|` hoặc `|o` là không có hoặc một; `o{` là không có hoặc nhiều; `|{` là ít nhất một.
- Trường ghi **“nếu có”** có thể để trống theo trạng thái nghiệp vụ. Ví dụ kế hoạch nháp chưa có người duyệt.
- Sơ đồ thể hiện quan hệ chính. Liên kết người tạo, người duyệt và điều kiện chi tiết nằm trong bảng giải thích.

**Trục dữ liệu:** bệnh nhân → đợt theo dõi → phiên bản kế hoạch → mục kế hoạch → từng nhiệm vụ → phản hồi của bệnh nhân.

Ví dụ: bệnh nhân An có một đợt theo dõi sau xuất viện. Bác sĩ duyệt kế hoạch có thuốc lúc 8 giờ mỗi ngày. Mỗi lần 8 giờ của từng ngày là một nhiệm vụ riêng. An xác nhận muộn vẫn phải gắn đúng lần dùng thuốc, không tạo thêm một liều mới.

## 1. Tài khoản, bệnh nhân, nhóm chăm sóc và ca trực

```mermaid
erDiagram
    "Tài khoản" |o--o| "Bệnh nhân" : "liên kết"
    "Tài khoản" ||--o{ "Thành viên nhóm" : "tham gia"
    "Nhóm chăm sóc" ||--o{ "Thành viên nhóm" : "gồm"
    "Nhóm chăm sóc" ||--o{ "Ca trực" : "tổ chức"
    "Ca trực" ||--o{ "Thành viên ca trực" : "phân công"
    "Thành viên nhóm" ||--o{ "Thành viên ca trực" : "tham gia ca"
    "Bệnh nhân" ||--o{ "Đợt theo dõi" : "có"
    "Đợt theo dõi" ||--o{ "Phân công nhóm chăm sóc" : "được chăm sóc"
    "Nhóm chăm sóc" ||--o{ "Phân công nhóm chăm sóc" : "phụ trách"
    "Đợt theo dõi" ||--o{ "Phân công nhân viên" : "được phân công"
    "Tài khoản" ||--o{ "Phân công nhân viên" : "phụ trách"
    "Đợt theo dõi" ||--o{ "Quyết định về đợt theo dõi" : "ghi nhận"
    "Quyết định về đợt theo dõi" ||--o{ "Rà soát việc khi kết thúc đợt" : "kèm theo"
    "Hồ sơ xử lý" ||--o{ "Rà soát việc khi kết thúc đợt" : "được rà soát"
```

| Bảng | Thông tin cần lưu | Quy tắc cần kiểm tra |
|---|---|---|
| **Tài khoản** | Mã tài khoản; tên đăng nhập; họ tên; vai trò; còn hoạt động hay không | Bốn vai trò: bệnh nhân, điều dưỡng, bác sĩ, quản trị viên. Đề xuất mỗi tài khoản một vai trò. Người phụ trách ca vẫn là điều dưỡng. |
| **Bệnh nhân** | Mã hồ sơ; mã bệnh nhân không trùng; tài khoản nếu có; họ tên; ngày sinh và liên hệ nếu có | Có thể lập hồ sơ trước khi cấp tài khoản. Mỗi tài khoản bệnh nhân liên kết tối đa một hồ sơ. Không lưu tuổi cố định vì tuổi thay đổi theo thời gian. |
| **Nhóm chăm sóc** | Mã nhóm; tên nhóm; còn hoạt động hay không | Nhóm phụ trách chăm sóc, không phải một tài khoản dùng chung. |
| **Thành viên nhóm** | Mã lần tham gia; nhóm; nhân viên; ngày bắt đầu và kết thúc tham gia | Giữ lịch sử nhân viên vào/ra nhóm; người đã rời nhóm không mặc nhiên còn quyền. |
| **Ca trực** | Mã ca; nhóm; giờ bắt đầu; giờ kết thúc; trạng thái | Giờ kết thúc sau giờ bắt đầu. Người có quyền lập và duyệt lịch chưa chốt. |
| **Thành viên ca trực** | Mã phân ca; ca trực; thành viên nhóm; có phụ trách ca hay không | Một người không được ghi hai lần trong cùng ca. Ca điều dưỡng đã công bố có đúng một điều dưỡng phụ trách. |
| **Đợt theo dõi** | Mã đợt; bệnh nhân; thời điểm xuất viện, bắt đầu, kết thúc dự kiến và kết thúc thực tế; trạng thái | Đề xuất trạng thái: nháp, đang theo dõi, đã kết thúc. Đến ngày dự kiến không tự kết thúc. |
| **Phân công nhóm chăm sóc** | Mã phân công; đợt theo dõi; nhóm; khoảng thời gian phụ trách; người phân công | Giữ lịch sử đổi nhóm. Đề xuất một nhóm chịu trách nhiệm tại một thời điểm, chưa chốt. |
| **Phân công nhân viên** | Mã phân công; đợt theo dõi; bác sĩ/điều dưỡng; trách nhiệm; khoảng thời gian phụ trách | Dùng khi cần phân công người cụ thể. Mô hình bác sĩ chính và bác sĩ trực chưa chốt. |
| **Quyết định về đợt theo dõi** | Mã quyết định; đợt; bác sĩ; loại quyết định; ngày kết thúc cũ/mới nếu có; lý do; thời điểm quyết định | Ghi nhận kích hoạt, gia hạn hoặc kết thúc. Không chỉ sửa ngày trên đợt rồi mất lịch sử. |
| **Rà soát việc khi kết thúc đợt** | Quyết định kết thúc; hồ sơ xử lý được rà soát; kết quả; sự kiện chứng minh; hồ sơ nhận chuyển nếu có | Từng việc còn mở phải được hoàn tất hoặc chuyển rõ sang nơi tiếp nhận. Không đổi đợt của lịch sử cũ để che việc chưa xong. |

**Bạn cần kiểm tra:** một bệnh nhân có thể có nhiều đợt lịch sử; việc cho phép nhiều đợt đang theo dõi cùng lúc vẫn chưa chốt. Quản trị viên quản lý tài khoản nhưng không mặc nhiên đọc mọi hồ sơ.

## 2. Kế hoạch, lịch, từng nhiệm vụ và nhắc nhở

```mermaid
erDiagram
    "Đợt theo dõi" ||--o{ "Phiên bản kế hoạch" : "có"
    "Tài khoản" |o--o{ "Phiên bản kế hoạch" : "bác sĩ duyệt"
    "Phiên bản kế hoạch" ||--o{ "Mục kế hoạch" : "bao gồm"
    "Mục kế hoạch" ||--o| "Chi tiết thuốc" : "nếu là thuốc"
    "Mục kế hoạch" ||--o{ "Lịch thực hiện" : "có lịch"
    "Lịch thực hiện" ||--o{ "Nhiệm vụ cụ thể" : "sinh ra"
    "Nhiệm vụ cụ thể" |o--o{ "Ghi nhận dùng thuốc" : "được xác nhận"
    "Mục kế hoạch" ||--o{ "Ghi nhận dùng thuốc" : "thuốc đã chỉ định"
    "Nhiệm vụ cụ thể" |o--o{ "Phiếu theo dõi định kỳ" : "được phản hồi"
    "Nhiệm vụ cụ thể" |o--o{ "Thông báo" : "được nhắc"
    "Thông báo" ||--o{ "Lần gửi thông báo" : "gửi hoặc thử lại"
```

| Bảng | Thông tin cần lưu | Quy tắc cần kiểm tra |
|---|---|---|
| **Phiên bản kế hoạch** | Mã phiên bản; đợt; số phiên bản; bản trước nếu có; trạng thái; người tạo; bác sĩ duyệt và thời điểm duyệt; khoảng hiệu lực; tóm tắt xuất viện; chỉ số nền nếu có; hướng dẫn hành động; lý do thay đổi; trạng thái tạo lịch | Bản nháp chưa sinh nhắc. Nội dung đã duyệt không sửa đè. Không tự điền chỉ số nền bình thường khi chưa có dữ liệu. Cùng đợt không có hai bản hiệu lực chồng lấn. |
| **Mục kế hoạch** | Mã mục; phiên bản kế hoạch; mã liên hệ cùng mục qua các phiên bản; loại mục; tiêu đề; hướng dẫn; khoảng hiệu lực; phiên bản biểu mẫu nếu có | Loại mục: thuốc, theo dõi định kỳ, hướng dẫn, tái khám. Mã liên hệ giúp nhận ra cùng một mục sau khi đổi kế hoạch. |
| **Chi tiết thuốc** | Mục kế hoạch; tên thuốc; liều; đơn vị; mô tả liều; đường dùng; cách dùng theo lịch hoặc khi cần; điều kiện dùng khi cần | Thuốc dùng khi cần không tự sinh lịch cố định. Nội dung thuốc phải thuộc kế hoạch bác sĩ đã xác nhận. |
| **Lịch thực hiện** | Mã lịch; mục kế hoạch; giờ địa phương; múi giờ; quy luật lặp; ngày bắt đầu/kết thúc; khoảng thời gian được phản hồi nếu có | Ví dụ: hằng ngày lúc 8 giờ và 20 giờ là hai giờ lịch. Lịch là quy tắc, chưa phải từng lần thực hiện. |
| **Nhiệm vụ cụ thể** | Mã nhiệm vụ; lịch nguồn; mã nhận diện cùng lần thực hiện qua các phiên bản; giờ dự kiến; hạn phản hồi; trạng thái; lý do hủy; nhiệm vụ thay thế nếu có | Ví dụ: thuốc lúc 8 giờ ngày 28/11. Trạng thái: chờ thực hiện, đã hoàn thành, đã hủy. Quá hạn không đồng nghĩa bỏ thuốc. Không có hai nhiệm vụ chưa hủy cho cùng lần thực hiện. |
| **Ghi nhận dùng thuốc** | Mã ghi nhận; mục thuốc; nhiệm vụ nếu dùng theo lịch; bệnh nhân; lần/ngày được xác nhận; giờ dùng thực tế nếu bệnh nhân khai; giờ ghi nhận; nguồn xác nhận; trạng thái; bản bị thay thế nếu sửa; mã chống gửi trùng | Tick bù gắn đúng lần cũ. Giờ xác nhận khác giờ uống. Thuốc khi cần có thể không có nhiệm vụ. Mỗi nhiệm vụ có tối đa một phản hồi hiện hành. |
| **Thông báo** | Mã thông báo; người nhận; nhiệm vụ, hồ sơ xử lý hoặc phiên bản lịch tái khám liên quan nếu có; loại; giờ dự kiến gửi; nội dung; trạng thái; mã chống trùng | Tách việc cần làm khỏi việc gửi nhắc. Có thể có thông báo chung không gắn nhiệm vụ. |
| **Lần gửi thông báo** | Mã lần gửi; thông báo; thời điểm thử gửi; kênh; kết quả; mã phía dịch vụ gửi; lỗi; thời điểm nhận/đọc nếu có bằng chứng | Mỗi lần thử lại là một bản ghi. Gửi thành công chưa chắc người bệnh đã đọc. Lỗi gửi không phải bệnh nhân không tuân thủ. |

**Ví dụ tick bù:** nhiệm vụ sáng 28/11 được xác nhận ngày 29/11. Hệ thống giữ cả ngày của nhiệm vụ và giờ xác nhận. Không mặc định người bệnh uống thuốc vào giờ họ tick.

**Khi bác sĩ đổi kế hoạch:** giữ nhiệm vụ quá khứ và kết quả cũ; thay nhiệm vụ tương lai bị ảnh hưởng. Nếu đổi giờ của cùng một lần dùng, vẫn nhận diện đó là cùng một lần để tránh nhắc trùng. Việc kế hoạch được duyệt và việc tạo lịch thành công được ghi riêng để xử lý lỗi.

## 3. Phiếu theo dõi, báo triệu chứng và sàng lọc

```mermaid
erDiagram
    "Đợt theo dõi" ||--o{ "Phiếu theo dõi định kỳ" : "nhận"
    "Phiên bản kế hoạch" ||--o{ "Phiếu theo dõi định kỳ" : "làm căn cứ"
    "Phiên bản biểu mẫu" ||--o{ "Phiếu theo dõi định kỳ" : "quy định câu hỏi"
    "Đợt theo dõi" ||--o{ "Báo cáo triệu chứng" : "nhận"
    "Báo cáo triệu chứng" ||--o{ "Liên kết tin nhắn gốc" : "có nguồn"
    "Tin nhắn" ||--o{ "Liên kết tin nhắn gốc" : "được trích xuất"
    "Phiếu theo dõi định kỳ" |o--o{ "Kết quả sàng lọc" : "được đánh giá"
    "Báo cáo triệu chứng" |o--o{ "Kết quả sàng lọc" : "được đánh giá"
    "Phiên bản bộ quy tắc" ||--o{ "Kết quả sàng lọc" : "được áp dụng"
    "Kết quả sàng lọc" |o--o{ "Nguồn của hồ sơ xử lý" : "làm căn cứ"
    "Hồ sơ xử lý" ||--o{ "Nguồn của hồ sơ xử lý" : "tập hợp"
```

| Bảng | Thông tin cần lưu | Quy tắc cần kiểm tra |
|---|---|---|
| **Phiên bản biểu mẫu** | Mã biểu mẫu; số phiên bản; câu hỏi và lựa chọn; trạng thái; người duyệt và thời điểm duyệt nếu có | Khi đổi câu hỏi không làm thay đổi ý nghĩa câu trả lời đã lưu. Người duyệt chưa chốt. |
| **Phiếu theo dõi định kỳ** | Mã phiếu; đợt; phiên bản kế hoạch; nhiệm vụ nếu có; phiên bản biểu mẫu; người gửi; thời điểm quan sát và gửi; PEF/SpO₂ nếu đo; lý do thiếu nếu có; câu trả lời; ghi chú; mã chống gửi trùng | Chưa đo khác bình thường; chưa trả lời khác trả lời “không”. Quan sát mới tạo phiếu mới. Cho phép phiếu ngoài lịch là đề xuất chưa chốt. |
| **Báo cáo triệu chứng** | Mã báo cáo; đợt; phiên bản kế hoạch; người gửi; kênh biểu mẫu/hội thoại; thời điểm khởi phát nếu biết; thời điểm báo; lời kể gốc; thông tin trích xuất; trạng thái làm rõ; mã chống gửi trùng | Hai kênh dùng cùng loại báo cáo. AI trích xuất không đồng nghĩa nhân viên y tế đã xác minh. Báo triệu chứng không tự hoàn thành phiếu theo dõi định kỳ. |
| **Liên kết tin nhắn gốc** | Mã báo cáo triệu chứng; mã tin nhắn | Một báo cáo có thể dựa trên nhiều lượt hỏi/đáp; giữ được nội dung gốc. |
| **Phiên bản bộ quy tắc** | Mã bộ quy tắc; số phiên bản; loại; nội dung; trạng thái; người duyệt; thời điểm duyệt và hiệu lực | Tách quy tắc sàng lọc chuyên môn với quy tắc nhắc/liên hệ. Chưa chốt ngưỡng, không lấy ngưỡng code cũ làm mặc định đã duyệt. |
| **Kết quả sàng lọc** | Mã đánh giá; phiếu hoặc báo cáo nguồn; phiên bản quy tắc; thời điểm; kết quả; lý do; bản dữ liệu dùng để đánh giá; hướng dẫn khẩn nếu có; trạng thái xử lý | Mỗi lần đánh giá dựa đúng một phiếu hoặc một báo cáo. Có trạng thái chưa đủ dữ liệu. Chạy lại giữ lịch sử đánh giá trước. |
| **Nguồn của hồ sơ xử lý** | Hồ sơ xử lý; một nguồn là kết quả sàng lọc, nhiệm vụ, yêu cầu đổi lịch hoặc tin nhắn; thời điểm liên kết; lý do | Một hồ sơ có nhiều nguồn, mỗi dòng chỉ một nguồn. Phải cùng bệnh nhân và đợt. Mất phản hồi dựa vào nhiệm vụ theo dõi định kỳ bị lỡ, không dựa vào thiếu tick thuốc. |

**Ba việc phải phân biệt:** lưu phiếu thành công → sàng lọc thành công → chuyển cho nhân viên thành công. Lỗi ở bước sau không được hiển thị là mọi việc đã xong. Hướng dẫn khẩn không phải chờ điều dưỡng nhận hồ sơ.

## 4. Nhân viên xử lý, bác sĩ quyết định và bàn giao

“Hồ sơ xử lý” ở đây là một việc cần theo dõi đến khi có kết quả, như cảnh báo triệu chứng, yêu cầu liên hệ khi mất phản hồi hoặc hỗ trợ đổi lịch. Đây không phải toàn bộ bệnh án của bệnh nhân.

```mermaid
erDiagram
    "Đợt theo dõi" ||--o{ "Hồ sơ xử lý" : "phát sinh"
    "Hồ sơ xử lý" ||--o{ "Lịch sử xử lý" : "ghi lại"
    "Hồ sơ xử lý" ||--o{ "Đánh giá của bác sĩ" : "được xem xét"
    "Đánh giá của bác sĩ" ||--o{ "Việc cần làm tiếp" : "yêu cầu"
    "Hồ sơ xử lý" ||--o{ "Phân công xử lý" : "giao trách nhiệm"
    "Tài khoản" ||--o{ "Phân công xử lý" : "nhận trách nhiệm"
    "Ca trực" ||--o{ "Phiếu bàn giao" : "giao đi"
    "Phiếu bàn giao" ||--|{ "Mục bàn giao" : "gồm"
    "Đợt theo dõi" ||--o{ "Mục bàn giao" : "cần chú ý"
    "Hồ sơ xử lý" |o--o{ "Mục bàn giao" : "việc chưa xong"
    "Mục bàn giao" |o--o| "Phân công xử lý" : "tạo khi nhận"
```

| Bảng | Thông tin cần lưu | Quy tắc cần kiểm tra |
|---|---|---|
| **Hồ sơ xử lý** | Mã hồ sơ; đợt; nhóm; loại việc; ưu tiên; nguy cơ lâm sàng nếu có; trạng thái; giờ mở; hạn phản hồi; giờ hoàn tất; kết quả; quy tắc vận hành liên quan; số phiên bản cập nhật | Trạng thái đề xuất: chờ tiếp nhận, đang xử lý, chờ bác sĩ, đã hoàn tất. Ưu tiên công việc khác nguy cơ lâm sàng; mất liên lạc không tự là bệnh nặng. |
| **Lịch sử xử lý** | Mã sự kiện; hồ sơ; người hoặc hệ thống thực hiện; loại hành động; thời điểm; lý do; nội dung; trạng thái trước/sau; hồ sơ liên quan nếu có | Lưu từng lần liên hệ, chuyển bác sĩ, đổi ưu tiên, đóng hoặc mở lại. Không ghi đè dữ liệu trước. |
| **Phân công xử lý** | Mã phân công; hồ sơ; nhân viên; loại trách nhiệm; lúc giao, nhận và kết thúc; mục bàn giao tạo ra phân công nếu có | Tách trách nhiệm điều phối và đánh giá chuyên môn. Mỗi loại có tối đa một người đang nhận. Điều dưỡng vẫn điều phối khi chờ bác sĩ. |
| **Đánh giá của bác sĩ** | Mã đánh giá; hồ sơ; bác sĩ; lúc yêu cầu, nhận và quyết định; trạng thái; quyết định; lý do; phiên bản kế hoạch mới nếu có | Chỉ bác sĩ được phân công xác nhận quyết định. Sửa quyết định đã xác nhận phải có ghi nhận mới liên kết bản trước. |
| **Việc cần làm tiếp** | Mã việc; đánh giá bác sĩ nguồn; nhóm chịu trách nhiệm; người được giao; người thực sự nhận; hướng dẫn; hạn; trạng thái; thời điểm nhận/hoàn thành; bằng chứng hoàn thành | Được giao chưa phải đã nhận; gửi hướng dẫn chưa phải đã thực hiện. Khi đang xử lý phải có người nhận cụ thể. |
| **Phiếu bàn giao** | Mã phiếu; ca giao; ca nhận; người lập; thời điểm lập; trạng thái | Nhóm nhiều mục bàn giao, không tự đóng hồ sơ hoặc đặt lại thời gian chờ. |
| **Mục bàn giao** | Mã mục; phiếu; đợt; hồ sơ xử lý nếu có; loại trách nhiệm; phân công nguồn; người giao; người dự kiến nhận; bản tóm tắt; việc tiếp theo; người kiểm tra; giờ gửi; người nhận và giờ nhận; trạng thái | Từng mục được nhận riêng. Có thể bàn giao bệnh nhân cần chú ý dù chưa có hồ sơ xử lý. Một mục chuyển một loại trách nhiệm. |

**Khi bàn giao:** gửi phiếu chưa chuyển trách nhiệm. Khi người nhận xác nhận, hệ thống đồng thời kết thúc phân công cũ và tạo phân công mới; kiểm tra phân công nguồn chưa bị thay đổi. Việc tiếp theo còn mở cũng phải có người tiếp tục rõ ràng.

Hai điều dưỡng cùng nhận một việc thì chỉ một người thành công. “Quá hạn” được theo dõi cùng trạng thái đang xử lý/chờ bác sĩ, không thay thế trạng thái đó. Không liên hệ được không phải lý do tự đóng hồ sơ.

## 5. Tái khám và đổi lịch

```mermaid
erDiagram
    "Đợt theo dõi" ||--o{ "Cuộc tái khám" : "có"
    "Mục kế hoạch" ||--o{ "Cuộc tái khám" : "yêu cầu"
    "Cuộc tái khám" ||--o{ "Phiên bản lịch tái khám" : "giữ lịch sử"
    "Cuộc tái khám" ||--o{ "Yêu cầu đổi lịch" : "được đề nghị"
    "Cuộc tái khám" ||--o{ "Xác nhận đã tái khám" : "được báo lại"
    "Phiên bản lịch tái khám" ||--o{ "Xác nhận đã tái khám" : "đúng lịch"
```

| Bảng | Thông tin cần lưu | Quy tắc cần kiểm tra |
|---|---|---|
| **Cuộc tái khám** | Mã cuộc tái khám; đợt; mục kế hoạch nguồn; phiên bản lịch đang dùng nếu có | Là cuộc hẹn cần theo dõi; không xây hệ thống đặt chỗ khám. |
| **Phiên bản lịch tái khám** | Mã phiên bản; cuộc tái khám; số phiên bản; ngày giờ nếu có; địa điểm; hướng dẫn; trạng thái; người xác nhận và thời điểm | Chưa có giờ cụ thể thì giữ hướng dẫn đặt lịch. Chỉ bản đã xác nhận mới trở thành lịch hiện hành. |
| **Yêu cầu đổi lịch** | Mã yêu cầu; cuộc tái khám; người yêu cầu; thời điểm; lý do; thời gian mong muốn; trạng thái; phiên bản lịch mới nếu có | Chờ xử lý thì lịch cũ vẫn còn. Có thể tạo hồ sơ hỗ trợ cho nhân viên. |
| **Xác nhận đã tái khám** | Mã ghi nhận; cuộc tái khám; phiên bản lịch; bệnh nhân; ngày đi khám nếu khai; lúc xác nhận; nội dung; nguồn; bản trước nếu sửa | Xác nhận muộn được ghi là bệnh nhân tự khai. Chưa xác nhận không đồng nghĩa bỏ khám. |

Ngày giờ tái khám chính thức nằm ở phiên bản lịch đã xác nhận. Khi đổi lịch, dừng nhắc tương lai của bản cũ. Không có hai nơi độc lập cùng sửa ngày giờ của một cuộc tái khám.

## 6. Hội thoại, nguồn trả lời, kho vector và nhật ký

```mermaid
erDiagram
    "Bệnh nhân" ||--o{ "Cuộc hội thoại" : "có"
    "Cuộc hội thoại" ||--o{ "Tin nhắn" : "gồm"
    "Tin nhắn" ||--o{ "Nguồn trích dẫn" : "dẫn nguồn"
    "Phiên bản kế hoạch" |o--o{ "Nguồn trích dẫn" : "nguồn cá nhân"
    "Phiên bản tài liệu" |o--o{ "Nguồn trích dẫn" : "nguồn kiến thức"
    "Phiên bản tài liệu" ||--o{ "Liên kết đoạn tri thức" : "quản lý"
    "Đoạn tri thức vector cũ" ||--o{ "Liên kết đoạn tri thức" : "giữ nguyên"
    "Tin nhắn" |o--o{ "Nguồn của bản tóm tắt" : "làm căn cứ"
    "Bản tóm tắt AI" ||--o{ "Nguồn của bản tóm tắt" : "truy vết"
    "Đợt theo dõi" ||--o{ "Bản tóm tắt AI" : "được tóm tắt"
```

| Bảng | Thông tin cần lưu | Quy tắc cần kiểm tra |
|---|---|---|
| **Cuộc hội thoại** | Mã cuộc hội thoại; bệnh nhân; tài khoản sở hữu; thời điểm tạo; tiêu đề | Không trộn hội thoại hoặc bộ nhớ của hai bệnh nhân. |
| **Tin nhắn** | Mã tin; cuộc hội thoại; thứ tự; vai trò người gửi; nội dung; thời điểm; đợt và phiên bản kế hoạch liên quan nếu có; trạng thái kiểm tra an toàn | Lưu ngữ cảnh theo từng tin/lượt để biết AI đã dùng kế hoạch nào. Thứ tự không trùng trong một cuộc hội thoại. |
| **Nguồn trích dẫn** | Mã trích dẫn; tin nhắn; loại nguồn; phiên bản kế hoạch hoặc tài liệu/đoạn tri thức; nội dung nguồn tại lúc trả lời; trang nếu có; mã kiểm tra nội dung | Mỗi dòng trỏ đúng một loại nguồn. Nguồn kế hoạch cá nhân khác nguồn tài liệu chung. Giữ bằng chứng khi nguồn đổi về sau. |
| **Phiên bản tài liệu** | Mã phiên bản; mã tài liệu; nhãn phiên bản; địa chỉ nguồn; mã kiểm tra nội dung; trạng thái; người duyệt và thời điểm nếu có | Bổ sung lớp quản lý nguồn được duyệt. Không tự coi toàn bộ tài liệu cũ là đã duyệt. |
| **Liên kết đoạn tri thức** | Phiên bản tài liệu; mã đoạn tri thức cũ; mã kiểm tra nội dung khi lập liên kết | Nối quản lý tài liệu mới với kho vector giữ lại; không cần tạo lại vector chỉ để thêm thông tin phê duyệt. |
| **Đoạn tri thức vector cũ** | Giữ mã đoạn; nội dung; vector; tài liệu; số trang; trích dẫn và thông tin bổ sung hiện có | Giữ nguyên dữ liệu cũ. Cần kiểm tra cấu trúc DB thực tế trước triển khai, vì hiện tại mới đối chiếu script. |
| **Bản tóm tắt AI** | Mã tóm tắt; đợt; hồ sơ xử lý nếu có; mục đích; nội dung AI; thời điểm tạo; người kiểm tra; thời điểm kiểm tra; nội dung đã kiểm tra nếu có | Giữ cả bản AI và bản nhân viên kiểm tra; không coi tóm tắt là quyết định chuyên môn. |
| **Nguồn của bản tóm tắt** | Bản tóm tắt; một nguồn là tin nhắn, phiếu theo dõi, báo triệu chứng, lịch sử xử lý, đánh giá bác sĩ hoặc phiên bản kế hoạch | Nhiều dòng cho nhiều nguồn. Khi dùng dữ liệu thuốc/tái khám/nhiệm vụ thì bổ sung liên kết nguồn tương ứng. Nguồn phải đúng bệnh nhân. |
| **Nhật ký kiểm toán** | Mã sự kiện; người hoặc hệ thống thực hiện; hành động; đối tượng bị tác động; thời điểm; lý do; mã theo dõi; tóm tắt thay đổi | Truy được ai làm gì, lúc nào. Không thay thế lịch sử nghiệp vụ chi tiết. Quyền đọc và bảo vệ khỏi sửa/xóa cần thiết kế khi triển khai. |
| **Hàng đợi sự kiện cần xử lý** | Mã sự kiện; mã chống trùng; đối tượng nguồn; nội dung cần xử lý/gửi; lúc tạo; trạng thái; số lần thử; lỗi gần nhất | Lưu cùng thay đổi nghiệp vụ để có thể thử lại khi gửi/chuyển bị lỗi. Khác với bảng ghi từng lần gửi thông báo thực tế. |

Kho vector cũ tương ứng bảng `medical_knowledge_chunks` trong bản kỹ thuật. Tên này giữ nguyên để tránh nhầm phần cần bảo toàn. Các phần đăng nhập, phiên đăng nhập và nhật ký kỹ thuật chi tiết sẽ được đặc tả sau.

## 7. Các nguyên tắc áp dụng cho toàn bộ sơ đồ

1. **Đúng bệnh nhân, đúng đợt:** liên kết nhiều bảng không được nối nhầm hồ sơ hai người hoặc hai đợt. Phiếu, nhiệm vụ và kế hoạch phải khớp nhau; thuốc xác nhận phải đúng mục thuốc của nhiệm vụ.
2. **Giữ lịch sử:** sửa kế hoạch, đổi lịch, chỉnh phản hồi và bàn giao đều phải truy được bản trước. Vô hiệu hóa tài khoản không làm mất lịch sử người đó đã thực hiện.
3. **Giờ thực hiện khác giờ ghi nhận:** phân biệt lúc dự kiến, lúc thực tế xảy ra, lúc bệnh nhân gửi, lúc hệ thống gửi, lúc nhân viên nhận và lúc hoàn tất. Hiển thị giờ Việt Nam.
4. **Không tạo trùng khi thử lại:** gửi lại cùng yêu cầu không tạo thêm phiếu, lần dùng thuốc, nhiệm vụ hoặc thông báo. Cùng mã chống trùng nhưng khác nội dung phải báo xung đột.
5. **Không mất trách nhiệm:** khi nhận việc/bàn giao, các thay đổi liên quan phải cùng thành công hoặc cùng thất bại. Không tồn tại trạng thái người cũ đã mất trách nhiệm nhưng người mới chưa nhận.
6. **Không suy diễn dữ liệu thiếu:** chưa đo, không có thiết bị, chưa trả lời, trả lời không có triệu chứng và chỉ số bình thường là các trường hợp khác nhau.
7. **Không tự kết luận hoàn tất:** check-in tốt hơn, hết ngày theo dõi, không liên hệ được hay gửi hướng dẫn xong không tự đóng việc đang cần nhân viên đánh giá.
8. **Quyền theo phạm vi công việc:** có tài khoản bác sĩ/điều dưỡng chưa đủ; còn phải đúng phân công, nhóm, ca và bệnh nhân được phép truy cập.
9. **Tách thông tin bệnh nhân tự khai và đã xác minh:** xác nhận thuốc, tái khám, lời kể và thông tin AI trích xuất phải giữ nguồn; nhân viên xác nhận là một hành động riêng.

## 8. Đối chiếu các tình huống sử dụng

| Tình huống | Các bảng phục vụ chính | Điểm bạn cần xem đúng chưa |
|---|---|---|
| UC-CP-01 — Bác sĩ lập và duyệt kế hoạch | Đợt theo dõi, Phiên bản kế hoạch, Mục kế hoạch, Lịch thực hiện, Nhiệm vụ cụ thể | Chỉ bản duyệt sinh nhắc; đổi kế hoạch giữ lịch sử. |
| UC-CI-01 — Bệnh nhân gửi phiếu định kỳ | Phiếu theo dõi định kỳ, Phiên bản biểu mẫu, Kết quả sàng lọc | Không tự điền dữ liệu bình thường; gửi lại không trùng. |
| UC-RM-01 — Nhắc và xác nhận thuốc | Chi tiết thuốc, Nhiệm vụ cụ thể, Ghi nhận dùng thuốc, Thông báo | Tick bù đúng ngày/lần; thuốc khi cần không bị ép theo lịch. |
| UC-NR-01 — Liên hệ khi mất phản hồi | Nhiệm vụ cụ thể, Lần gửi thông báo, Hồ sơ xử lý, Phiên bản bộ quy tắc | Dựa vào lịch theo dõi định kỳ, không dựa vào thiếu tick thuốc. |
| UC-SY-01 — Chủ động báo triệu chứng | Báo cáo triệu chứng, Liên kết tin nhắn gốc, Kết quả sàng lọc | Biểu mẫu và hội thoại chung quy trình; không yêu cầu khai lại dữ liệu đã có. |
| UC-QA-01 — Hỏi đáp có nguồn | Tin nhắn, Nguồn trích dẫn, Phiên bản kế hoạch, Phiên bản tài liệu | Đúng kế hoạch và nguồn tại thời điểm trả lời. |
| UC-AL-01 — Điều dưỡng xử lý cảnh báo | Hồ sơ xử lý, Nguồn của hồ sơ xử lý, Phân công xử lý, Lịch sử xử lý | Một người nhận mỗi loại trách nhiệm; hoàn tất có lý do. |
| UC-DR-01 — Bác sĩ đánh giá | Đánh giá của bác sĩ, Việc cần làm tiếp, Phiên bản kế hoạch | Quyết định và việc thực hiện sau đó được theo dõi riêng. |
| UC-FU-01 — Theo dõi tái khám | Cuộc tái khám, Phiên bản lịch tái khám, Yêu cầu đổi lịch, Xác nhận đã tái khám | Giữ lịch cũ tới khi xác nhận lịch mới; cho xác nhận muộn. |
| UC-SH-01 — Bàn giao ca | Ca trực, Phiếu bàn giao, Mục bàn giao, Phân công xử lý | Người nhận xác nhận từng mục; không đặt lại thời gian chờ. |
| UC-EP-01 — Kết thúc hoặc gia hạn | Quyết định về đợt theo dõi, Rà soát việc khi kết thúc đợt, Nhiệm vụ cụ thể | Bác sĩ quyết định; việc mở được giải quyết/chuyển rõ; không tự ngừng thuốc. |

## 9. Những chỗ còn cần bạn kiểm tra và chốt sau

Các mục dưới đây vẫn là điểm mở của bản gốc, chưa được bản dịch tự quyết định:

| Vấn đề | Cần làm rõ điều gì |
|---|---|
| Đợt và nhóm phụ trách | Một bệnh nhân được có bao nhiêu đợt đang hoạt động? Một đợt có một hay nhiều nhóm cùng chịu trách nhiệm? |
| Bác sĩ và quyền xử lý | Có bác sĩ chính và bác sĩ trực không? Ai được đóng từng mức cảnh báo? |
| Ca trực và bàn giao | Ai lập/duyệt lịch? Nếu hết ca chưa có người nhận thì ai tiếp tục có quyền xử lý? |
| Nhắc và mất phản hồi | Nhắc bao nhiêu lần, bằng kênh nào; khi nào chuyển liên hệ; hạn phản hồi mỗi loại việc là bao lâu? |
| Biểu mẫu và sàng lọc | Tuổi tham gia, câu hỏi bắt buộc, chỉ số và quy tắc chuyên môn nào được duyệt? |
| Nhiều báo cáo cùng vấn đề | Khi nào gắn vào hồ sơ xử lý cũ, khi nào tạo mới hoặc mở lại? |
| Hết hạn hoặc kết thúc đợt | Trong lúc chờ bác sĩ đánh giá có tiếp tục tạo nhiệm vụ không? Sau kết thúc có được báo triệu chứng/hỏi đáp không? Xử lý tái nhập viện hoặc ngừng tham gia thế nào? |
| Duyệt tài liệu và quy tắc | Ai duyệt nguồn, ai thu hồi nguồn, từ lúc nào không dùng nguồn đó cho câu trả lời mới? |
| Phản hồi bổ sung | Có cho gửi phiếu ngoài lịch không? Khi bệnh nhân sửa xác nhận thuốc, bản hiện hành được xác định thế nào? |

Để góp ý, bạn có thể chỉ tên bảng và điều muốn đổi, ví dụ: “Mục bàn giao cần thêm ghi chú của người nhận” hoặc “Một đợt chỉ có một nhóm chăm sóc”. Bản kỹ thuật sẽ được cập nhật theo những quyết định đã thống nhất.
