.PHONY: setup run ui-build ui-dev video up dev down db pgadmin migrate check fmt test reset-demo ontology bench-check bench bench-score

# `uv run` syncs the venv to exactly what it is asked for; without --all-extras it would
# uninstall the ASR libraries and the next run would reinstall ~2 GB of CUDA wheels.
UV_RUN = uv run --all-extras
# database commands import the app from backend/ but read .env from the repository root
MANAGE = PYTHONPATH=backend $(UV_RUN) python -m app.manage

setup:
	uv sync --all-extras
	$(UV_RUN) pre-commit install
	npm --prefix ui ci
	npm --prefix ui run build

run: migrate  # needs PostgreSQL: `make db`, or V2R_DATABASE_URL in .env
	$(UV_RUN) uvicorn app.main:app --app-dir backend --reload --port 8000

ui-build:  # the API serves ui/dist at http://localhost:8000
	npm --prefix ui ci
	npm --prefix ui run build

ui-dev:  # hot-reload UI on http://localhost:5173, proxied to the API on :8000
	npm --prefix ui run dev

video:  # regenerate the narration and re-render the landing-page intro film (see video/README.md)
	npm --prefix video ci
	npm --prefix video run voice
	npm --prefix video run render

migrate:  # apply pending Alembic migrations to V2R_DATABASE_URL
	$(MANAGE) migrate

reset-demo:  # empty the database and reseed the demo cases (Docker or local; no restart needed)
	$(MANAGE) reset-demo

db:  # only PostgreSQL in Docker, for `make run`
	docker compose up -d --wait postgres

pgadmin:  # pgAdmin 4 on http://localhost:5050 (development only)
	docker compose --profile tools up -d pgadmin

up:
	docker compose up -d --build

dev:  # Docker with backend/ and ui/dist mounted: Python edits reload, UI edits need `make ui-build`
	docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d --build

down:  # stops either `make up` or `make dev`, and pgAdmin; data stays in the volumes
	docker compose --profile tools down

fmt:
	$(UV_RUN) ruff format .
	$(UV_RUN) ruff check --fix .

ontology:  # rewrite schema, rules JSON, prompts and Cypher from data/forms/tirads-acr-2017/ontology.yaml
	cd backend && $(UV_RUN) python -m app.forms.tirads.export

check:
	cd backend && $(UV_RUN) python -m app.forms.tirads.export --check
	$(UV_RUN) ruff format --check .
	$(UV_RUN) ruff check .
	$(UV_RUN) mypy backend/app
	$(UV_RUN) pytest -m "not model"

test:
	$(UV_RUN) pytest -m "not model"

# SLM extraction benchmark (eval/slm). MODELS="qwen3:4b gemma3:4b" or empty for all; LAYER=clean | asr:<engine>
MODELS ?=
LAYER ?= clean
BENCH_MODELS = $(if $(MODELS),--models $(MODELS),--all)

bench-check:  # preflight: generated files, gold vs ontology, few-shot, Ollama, pulled models
	$(UV_RUN) python eval/slm/run_benchmark.py --check $(BENCH_MODELS) --layer $(LAYER)

bench:
	$(UV_RUN) python eval/slm/run_benchmark.py $(BENCH_MODELS) --layer $(LAYER)

bench-score:
	$(UV_RUN) python eval/slm/score.py
