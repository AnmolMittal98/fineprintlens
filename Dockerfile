# Stage 1: Build the React + Tailwind CSS v4 + Radix UI + Motion frontend
FROM node:22-slim AS frontend-builder
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm ci || npm install
COPY frontend/ ./
RUN npm run build

# Stage 2: Hardened non-root Python 3.12 FastAPI runtime
FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HOST=0.0.0.0 \
    PORT=8000 \
    CLAUSECATCHER_ENV=production \
    CLAUSECATCHER_BYOK_REQUIRED=true \
    CLAUSECATCHER_TRUST_PROXY=true \
    CLAUSECATCHER_RATE_LIMIT_PER_MIN=30

RUN useradd --create-home --shell /usr/sbin/nologin appuser

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src/ ./src/
COPY samples/sample_*.pdf ./samples/
COPY --from=frontend-builder /app/src/clausecatcher/static ./src/clausecatcher/static

RUN pip install --no-cache-dir . && chown -R appuser:appuser /app

USER appuser
EXPOSE 8000
CMD ["sh", "-c", "python -m clausecatcher.web --host ${HOST} --port ${PORT}"]
