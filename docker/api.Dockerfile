FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.4 /uv /bin/uv
WORKDIR /srv
COPY pyproject.toml ./
RUN uv sync --no-dev
COPY backend ./backend
COPY data ./data
CMD ["uv", "run", "uvicorn", "app.main:app", "--app-dir", "backend", "--host", "0.0.0.0", "--port", "8000"]
