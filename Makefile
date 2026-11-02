.PHONY: setup run ui up down check fmt test eval

setup:
	uv sync --all-extras
	uv run pre-commit install

run:
	uv run uvicorn app.main:app --app-dir backend --reload --port 8000

ui:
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
