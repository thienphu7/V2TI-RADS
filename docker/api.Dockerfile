# Voice2TI-RADS: one image serving the API, the built React UI and the local ASR engines.

# --- UI build ---------------------------------------------------------------
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ ./
RUN npm run build

# --- API --------------------------------------------------------------------
FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv
WORKDIR /srv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
COPY pyproject.toml uv.lock .python-version ./
# dependencies first so code changes skip this layer; the uv cache lives in BuildKit, not in the
# image, so a rebuild of this layer (new lock, new base image) reuses the downloaded CUDA wheels
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra asr --no-install-project
COPY alembic.ini ./
COPY backend ./backend
COPY data ./data
COPY --from=ui /ui/dist ./ui/dist
# CTranslate2 (PhoWhisper on GPU) loads cuBLAS / cuDNN from the nvidia-* wheels
ENV LD_LIBRARY_PATH=/srv/.venv/lib/python3.11/site-packages/nvidia/cublas/lib:/srv/.venv/lib/python3.11/site-packages/nvidia/cudnn/lib \
    V2T_UI_DIR=/srv/ui/dist \
    PYTHONPATH=/srv/backend
EXPOSE 8000
# apply pending migrations (V2T_DATABASE_URL), then serve; the API refuses an outdated schema
CMD ["sh", "-c", "/srv/.venv/bin/python -m app.manage migrate && exec /srv/.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port 8000"]
