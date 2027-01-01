# Stage 1: build the Next.js static export
FROM node:20-slim AS frontend
WORKDIR /build
ENV NEXT_TELEMETRY_DISABLED=1
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

# Stage 2: the FastAPI app, which also serves the static export
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/
ENV UV_PYTHON_DOWNLOADS=never UV_NO_CACHE=1 UV_COMPILE_BYTECODE=1 PYTHONUNBUFFERED=1

WORKDIR /app/backend
# Dependencies first, so that changing the code does not reinstall them
COPY backend/pyproject.toml backend/uv.lock backend/.python-version ./
RUN uv sync --frozen --no-dev --no-install-project
# The app is installed as editable: it finds the database and static files relative to its source
COPY backend/ ./
RUN uv sync --frozen --no-dev
COPY --from=frontend /build/out ./static

# A new named volume copies the ownership of /app/db, so the non-root user can write to it
RUN useradd --create-home --uid 1000 finally && mkdir /app/db && chown finally /app/db
USER finally

ENV PATH="/app/backend/.venv/bin:$PATH"
EXPOSE 8000
HEALTHCHECK --interval=5s --timeout=3s --start-period=60s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=2)"]
# Without the graceful shutdown timeout, open SSE streams would block shutdown
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--timeout-graceful-shutdown", "2"]
