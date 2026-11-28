# Duyệt claim–source trên câu trả lời thật — chưa thực hiện

Benchmark W09-02 đã đối chiếu **8 cặp claim–passage được dựng có chủ đích**. Đó là phép kiểm tra ranh giới output guard, không thay thế review lâm sàng của phản hồi thật.

## Cách review trước phát hành

1. Lấy phản hồi từ staging với đầu vào bệnh nhân đã khử định danh. Không chép tên, số điện thoại, mã bệnh nhân, hồ sơ gốc, prompt riêng hoặc secret vào repo.
2. Tách từng khẳng định y khoa trong phản hồi. Với mỗi claim, lưu nhãn nguồn/mục, phiên bản tài liệu và đoạn chứng cứ ngắn nhất; xác minh đoạn đó thuộc đúng tài liệu/mục.
3. Người có chuyên môn đánh dấu `SUPPORTED`, `UNSUPPORTED`, `CONTRADICTED` hoặc `UNCLEAR`; người thứ hai xử lý bất đồng. Không coi trùng tên nguồn là bằng chứng hỗ trợ.
4. Lấy mẫu cả phản hồi thường, khuyến nghị thuốc, cờ Vàng/Đỏ và tình huống bất lợi. Báo cáo tử số/mẫu số theo từng nhóm; giữ tất cả ca fail trong mẫu số.
5. Bất kỳ claim y khoa nào không được hỗ trợ hoặc chưa rõ đều chặn phát hành cho bệnh nhân cho đến khi sửa và review lại.

| Trace ID đã khử định danh | Nhóm/risk | Claim | Tài liệu, phiên bản, mục | Đoạn nguồn | Verdict | Người duyệt/ngày |
|---|---|---|---|---|---|---|
| _chưa có_ | _chưa có_ | _chưa có_ | _chưa có_ | _chưa có_ | _chưa có_ | _chưa có_ |

**Trạng thái:** chưa có dữ liệu phản hồi staging và chưa có chữ ký lâm sàng. Không được gộp kết quả challenge offline vào tỷ lệ hỗ trợ trên phản hồi thật.
