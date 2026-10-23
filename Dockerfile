# Mystery Engine: one container that serves the API and the built frontend
# from the same origin. See docs/deployment.md.
#
#   docker build -t mystery-engine .
#   docker run -p 8000:8000 -e DATABASE_URL=... -e CORS_ORIGINS=https://your.site mystery-engine
#
# Configuration comes only from environment variables at run time; no secret
# is baked into the image (.dockerignore excludes .env files).

# ---- 1. Build the frontend (static files) -----------------------------------
FROM node:24-slim AS frontend
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Same-origin deployment: the API is at /api on this site, so no base URL.
ENV VITE_API_BASE_URL=""
RUN npm run build

# ---- 2. Runtime: Python API + the built frontend ----------------------------
FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    APP_ENV=production \
    FRONTEND_DIST=/app/frontend-dist \
    PORT=8000
WORKDIR /app/backend
COPY backend/requirements.lock.txt ./
RUN pip install -r requirements.lock.txt
COPY backend/ ./
COPY --from=frontend /build/frontend/dist /app/frontend-dist

# Never run as root.
RUN useradd --system --uid 10001 --home-dir /app app && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/api/health', timeout=4)"
# Validates settings, migrates (forward only), seeds (idempotent), then serves.
CMD ["python", "scripts/start.py"]
