.PHONY: setup run ui ui-dev ui-build ui-legacy up down check fmt test eval

setup:
	uv sync --all-extras
	uv run pre-commit install

run:
	uv run uvicorn app.main:app --app-dir backend --reload --port 8000

ui:
	uv run uvicorn ui.web_api:app --host 127.0.0.1 --port 8502 --no-access-log

ui-build:
	npm --prefix ui/web ci
	npm --prefix ui/web run build

ui-dev:
	npm --prefix ui/web run dev

ui-legacy:
	uv run streamlit run ui/app.py --server.port 8501

up:
	docker compose up --build

down:
	docker compose down

fmt:
	uv run ruff format .
	uv run ruff check --fix .

check:
	uv run ruff format --check .
	uv run ruff check .
	uv run mypy backend/app
	uv run pytest -m "not model"

test:
	uv run pytest -m "not model"

eval:
	uv run python -m eval.run --split dev
