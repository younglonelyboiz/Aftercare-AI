#!/bin/sh
set -e
# Áp migration trước khi nhận request
alembic upgrade head
# Nạp dữ liệu demo nếu được yêu cầu (idempotent)
if [ "${SEED_DEMO_DATA:-false}" = "true" ]; then
  python -m scripts.seed_rebuild
fi
# 1 worker: scheduler W01-W04 chạy trong tiến trình API, nhiều worker sẽ chạy trùng job
exec uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 1 \
  --proxy-headers --forwarded-allow-ips='*'
