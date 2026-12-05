# syntax=docker/dockerfile:1
# Frontend Aftercare-AI. Build từ thư mục gốc repo:
#   docker build -f frontend/Dockerfile -t aftercare-web .

# ---------- Stage 1: build bundle tĩnh ----------
FROM node:22-alpine AS build
WORKDIR /app
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/vite.config.js ./
COPY frontend/public ./public
COPY frontend/src ./src
# Cùng origin với API (nginx proxy /api): cookie đăng nhập không bị chặn vì khác site
ARG VITE_API_URL=/api/v1
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build

# ---------- Stage 2: nginx phục vụ file tĩnh + proxy API ----------
FROM nginx:1.27-alpine AS runtime
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY deploy/proxy_params.inc /etc/nginx/conf.d/proxy_params.inc
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s CMD wget -qO- http://localhost/ >/dev/null || exit 1
