# Benchmark hiệu quả L2 cache

Bộ lệnh này chấm **chọn đúng cache entry theo câu hỏi**, lấy Top-3 bằng cosine rồi chạy B-1/B0–B5. B4a là `Q_new → Q_cache`; B4b là chiều ngược. B5 luôn chạy Guard; trên ngưỡng `high` chỉ bỏ NLI. Seed chỉ cần `seed_id` và câu hỏi; nội dung đáp án không được đọc hoặc chấm.

Dataset v2 đã rà có **22 seed, 245 query**: 133 dev và 112 test, gồm 56 PARAPHRASE và 89 NEAR_MISS. CLI mặc định đọc `queries_reviewed.jsonl`; bản `queries.jsonl` gốc được giữ nguyên. **10 câu EXACT chỉ nằm trong bước validate, không tham gia tune/chấm L2**; thực tế L2 dùng 126 dev và 109 test. Chỉ `NM-049` đổi nhãn theo tương đương câu hỏi, do Codex rà; không giả là hai người gán nhãn ban đầu đã đồng ý.

Đợt rà phát hiện và sửa `NM-049`, đồng thời trả lại bốn nhãn tôi đã sửa nhầm theo tiêu chí đáp án; xem `docs-rebuild/cache/CACHE_DATASET_V2_REVIEW.md`. `validate` in danh sách xung đột nếu dùng dataset khác, còn `calibrate/run` mặc định dừng khi còn xung đột. Chỉ dùng `--allow-label-conflicts` để thử exploratory, không lấy kết quả đó kết luận về cấu hình tốt nhất.

Chạy tại gốc repository, trong môi trường có model và các package trong `requirements.txt`:

```bash
python -m benchmarks.cache validate
python -m benchmarks.cache calibrate --out /tmp/cache_calibration
python -m benchmarks.cache run --lock /tmp/cache_calibration/lock.json --out /tmp/cache_test_report
```

Khi chưa có model NLI, có thể chạy riêng baseline bằng `calibrate --variants B-1 B0 B1`. Lệnh `run` tự lấy đúng danh sách cấu hình từ lock. Mỗi lần thử nên dùng thư mục output mới, lưu cả config, lock, dev curve, report và trace; xem [báo cáo tổng hợp](../../reports/cache/CACHE_BENCHMARK_REPORT.md).

`calibrate` quét ngưỡng **chỉ trên dev** với ngân sách mặc định 0 false-hit, 0 wrong-seed, 0 personal-served và **0 personal-L2-access** quan sát được. Nó ghi `lock.json` và `dev_curve.json`; lệnh `run` so hash dataset/config và metadata model với lock trước khi chấm test. Cấu hình không có điểm thỏa ngân sách được báo `no_feasible_dev_threshold`, không tự hạ chuẩn. `common` dùng ngưỡng chung; `tuned` dùng ngưỡng dev riêng. Chỉ sửa `config.json` trước khi calibrate; các ngưỡng và mẫu whitelist trong đó là **giá trị khởi tạo minh họa, chưa được duyệt**. Nên pin `embedding_revision` và `nli_revision` theo commit cụ thể để tái lập hoàn toàn.

Đầu ra test: `report.md` để đọc nhanh, `main.csv` để so sánh, `report.json` chứa Wilson 95%, breakdown theo loại đối kháng và latency HIT/MISS/BYPASS, `traces.jsonl` để xem từng câu và `manifest.json` ghi cấu hình phần cứng/chạy. Latency đo sau warm-up 3 lượt; số NLI là **cặp có hướng thực sự tính**, thêm số lần gọi model riêng. Biểu đồ có thể dựng từ `dev_curve.json`: X=`false_hit.rate`, Y=`correct_hit.rate`, với `wrong_seed.rate` là biến thứ ba.

Nếu chỉ có dataset v1, chuyển thành bản exploratory riêng:

```bash
python -m benchmarks.cache prepare-v1 --out /tmp/cache_v1_converted
python -m benchmarks.cache validate --seeds /tmp/cache_v1_converted/seeds.json --queries /tmp/cache_v1_converted/queries.jsonl --allow-unreviewed
```

Không dùng `--allow-unreviewed` cho kết luận chính thức. Bản v1 chuyển đổi giữ nhãn cũ, chia dev/test *đề xuất* theo family và buộc review lại trước khi dùng.

Đây là benchmark **thuật toán L2 trong RAM bằng PyTorch**, không phải kết quả triển khai PostgreSQL/pgvector hoặc ONNX ở ADR-001. L1 Redis, RAG, Output Guard, invalidation và end-to-end chưa đo; B-1 luôn chuyển tiếp nhưng không chạy RAG. Whitelist/prefilter và Guard là **quy tắc benchmark cấu hình được**, chưa được chứng minh tương đương code production. Không suy ra hit rate vận hành từ tập nhiều ca đối kháng.
