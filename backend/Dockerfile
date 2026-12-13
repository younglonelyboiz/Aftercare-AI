# syntax=docker/dockerfile:1
# Backend Aftercare-AI. Build từ thư mục gốc repo:
#   docker build -f backend/Dockerfile -t aftercare-backend .

# ---------- Stage 1: cài thư viện vào venv ----------
FROM python:3.10-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
# torch bản CPU trước (server không có GPU; bản CUDA nặng thêm vài GB)
RUN pip install --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple torch
COPY requirements.txt requirements.lock /tmp/
# requirements.lock khoá phiên bản đã kiểm thử; bỏ torch/nvidia/cuda/triton vì đã cài torch CPU ở trên
RUN grep -v -E '^(torch|import-linter)' /tmp/requirements.txt > /tmp/req.txt \
    && grep -v -E '^(torch|nvidia-|cuda-|triton|import-linter)' /tmp/requirements.lock > /tmp/constraints.txt \
    && pip install -r /tmp/req.txt -c /tmp/constraints.txt

# ---------- Stage 2: image chạy ----------
FROM python:3.10-slim AS runtime
# libgomp1: torch; libgl1, libglib2.0-0: docling (xử lý PDF tải lên)
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libgl1 libglib2.0-0 curl \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 1000 app
ENV PATH="/opt/venv/bin:$PATH" \
    PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/models \
    EMBEDDING_DEVICE=cpu RERANKER_DEVICE=cpu
COPY --from=builder /opt/venv /opt/venv
WORKDIR /app/backend
COPY --chown=app:app backend/src ./src
COPY --chown=app:app backend/migrations ./migrations
COPY --chown=app:app backend/scripts ./scripts
COPY --chown=app:app backend/alembic.ini ./alembic.ini
COPY --chown=app:app Data/seeds /app/Data/seeds
COPY --chown=app:app deploy/backend-entrypoint.sh /usr/local/bin/entrypoint.sh
RUN chmod +x /usr/local/bin/entrypoint.sh \
    && mkdir -p /models storage/knowledge && chown -R app:app /models storage
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD curl -fsS http://localhost:8000/health || exit 1
ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
