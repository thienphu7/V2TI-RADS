# Voice2TI-RADS: one image serving the API, the built React UI and the local ASR engines.
#
# Targets:
#   api (default)  hospital image, both engines; models are mounted (docker-compose.yml)
#   cloud-demo     CPU-only online demo (deploy/cloudrun): Zipformer baked in, no CUDA wheels
#                  docker build -f docker/api.Dockerfile --target cloud-demo \
#                    --build-arg ASR_EXTRA=asr-cpu -t v2t-demo .

# --- UI build ---------------------------------------------------------------
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY ui/ ./
RUN npm run build

# --- Zipformer model for the demo image (pinned as in eval/asr/download.py) ---
FROM python:3.11-slim AS zipformer
RUN pip install --no-cache-dir "huggingface_hub>=0.24"
# only the fp32 export the app loads (adapters/asr/zipformer.py), not the int8 copies
RUN python -c "from huggingface_hub import snapshot_download; snapshot_download('g-group-ai-lab/gipformer1.5-68M-rnnt', revision='dd9227dcd8705c13f33bdbe59728d546ab94480f', local_dir='/models/zipformer', allow_patterns=['encoder.onnx','decoder.onnx','joiner.onnx','tokens.txt','bpe.model','config.json','README.md'])" \
    && rm -rf /models/zipformer/.cache

# --- API --------------------------------------------------------------------
FROM python:3.11-slim AS runtime
COPY --from=ghcr.io/astral-sh/uv:0.13.7 /uv /bin/uv
WORKDIR /srv
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never
# "asr" = both engines with the CUDA runtime; "asr-cpu" = no CUDA wheels (demo image)
ARG ASR_EXTRA=asr
COPY pyproject.toml uv.lock .python-version ./
# dependencies first so code changes skip this layer; the uv cache lives in BuildKit, not in the
# image, so a rebuild of this layer (new lock, new base image) reuses the downloaded CUDA wheels
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --extra ${ASR_EXTRA} --no-install-project
COPY alembic.ini ./
COPY backend ./backend
COPY data ./data
COPY --from=ui /ui/dist ./ui/dist
# CTranslate2 (PhoWhisper on GPU) loads cuBLAS / cuDNN from the nvidia-* wheels
ENV LD_LIBRARY_PATH=/srv/.venv/lib/python3.11/site-packages/nvidia/cublas/lib:/srv/.venv/lib/python3.11/site-packages/nvidia/cudnn/lib \
    V2T_UI_DIR=/srv/ui/dist \
    PYTHONPATH=/srv/backend \
    PORT=8000
EXPOSE 8000
# apply pending migrations (V2T_DATABASE_URL), then serve; the API refuses an outdated schema.
# PORT is set by Cloud Run; 8000 elsewhere.
CMD ["sh", "-c", "/srv/.venv/bin/python -m app.manage migrate && exec /srv/.venv/bin/uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT}"]

# --- online demo: Zipformer only, on CPU --------------------------------------
FROM runtime AS cloud-demo
COPY --from=zipformer /models/zipformer /models/zipformer
# FORWARDED_ALLOW_IPS: Cloud Run's front end is the only peer, so uvicorn trusts its
# X-Forwarded-For (the client address recorded with consents) and X-Forwarded-Proto
ENV V2T_ASR_ZIPFORMER_DIR=/models/zipformer \
    V2T_ASR_MODES=fast \
    V2T_ASR_DEFAULT_ENGINE=fast \
    V2T_ASR_ZIPFORMER_THREADS=2 \
    FORWARDED_ALLOW_IPS=*

# --- hospital image (default target) ------------------------------------------
FROM runtime AS api
