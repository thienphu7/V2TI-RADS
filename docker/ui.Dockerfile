FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.4 /uv /bin/uv
WORKDIR /srv
COPY pyproject.toml ./
RUN uv sync --no-dev --extra ui
COPY ui ./ui
CMD ["uv", "run", "streamlit", "run", "ui/app.py", "--server.address", "0.0.0.0", "--server.port", "8501"]
