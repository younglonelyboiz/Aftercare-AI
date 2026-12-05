# Cache Benchmark Implementation Plan

**Goal:** Bộ CLI chạy ablation cache B-1/B0–B5, chuẩn bị JSONL, tune dev, chấm và xuất báo cáo.

**Architecture:** Package Python độc lập `benchmarks/cache/`, không import app/DB. Cosine exhaustive trên pool nhỏ trong RAM; adapter SentenceTransformers và Transformers local. Test dùng adapter giả riêng, không công bố như số đo model.

**Tech Stack:** Python 3.10+, numpy, sentence-transformers, transformers, torch; unittest cho kiểm thử không cần model.

**Spec:** `docs-rebuild/cache/CACHE_EFFICIENCY_REVIEW_TASK.md`. Người dùng đã yêu cầu triển khai từ protocol này; thực hiện trực tiếp trong phiên, không đổi product code.

## Global Constraints

- Không RAG, L1, DB, write-back hoặc thay dataset gốc.
- B4 phân hai chiều; B5 luôn qua Guard; không dùng gold labels để chọn ứng viên.
- Dữ liệu v1 chuyển đổi là exploratory, chưa phải tập test đã duyệt; phải báo rõ.
- Latency đo online model, không dùng score memoization; calibration được memoize riêng và không báo latency đó.

## Review Focus

- Top-3 có ứng viên đầu bị loại rồi chọn ứng viên sau: kiểm tra trace/seed.
- Mẫu số wrong seed và false hit khác nhau; zero-hit precision N/A.
- Dev/test trùng family hoặc query: reject; legacy không tự tạo nhãn đã duyệt.
- NLI label mapping không rõ: reject; direction và vùng B5 kiểm tra bằng adapter giả.
- Tập rỗng, ngưỡng không hữu hạn, config/model/dataset khác file khóa: reject.

## Tasks

- [x] `data.py`: load/validate JSONL v2, seeds; chuyển v1 vào thư mục riêng; kiểm tra nhãn và leakage.
- [x] `rules.py`, `models.py`, `engine.py`: normalize/Guard, whitelist margin cố định, lazy local models, Top-3 và B0–B5. Test selection/direction/call counts.
- [x] `metrics.py`, `runner.py`, `__main__.py`: Wilson, per-group/attack, traces/CSV/Markdown, calibration grid dev, freeze/check provenance, lặp timing.
- [x] `config.json`, `requirements.txt`, `README.md`, `tests/test_benchmark.py`: cấu hình mẫu, lệnh chạy, giới hạn và kiểm tra regression/CLI bằng adapter giả; compile và validate dataset v2 hiện có.

Không commit hoặc chạy tải model lớn tự động. Bản local PyTorch/RAM được ghi rõ khác ONNX/pgvector trong ADR.
