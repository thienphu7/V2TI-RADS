# Onboarding

From a clone to a running app, a finished case and a first change. Commands are for Git Bash on
Windows, or any Linux / macOS shell, from the repository root.

## What you need

- [ ] Git, and Chrome or Edge for the microphone
- [ ] [uv](https://docs.astral.sh/uv/) (it installs Python 3.11 by itself)
- [ ] Node.js 22 (as in CI and Docker)
- [ ] Docker Desktop, for PostgreSQL
- [ ] `make`. Windows has none: `winget install ezwinports.make`, or use the plain commands below
- [ ] Write access to the GitHub repository (ask its admin, see [handover](handover.md#people-and-access))

No GPU, model or API key is needed to run the app: you type the dictation instead of speaking it.

## Run it

- [ ] Get the code and your settings file:

  ```bash
  git clone https://github.com/thienphu7/Voice2RADS.git
  cd Voice2RADS
  cp .env.example .env
  ```

- [ ] In `.env`:
  - set `POSTGRES_PASSWORD`, and put the same password in `V2R_DATABASE_URL` (letters, digits, `-`, `_`, `.`);
  - if another PostgreSQL uses port 5432, change `POSTGRES_PORT` and the port in `V2R_DATABASE_URL`;
  - set `V2R_SLM_BACKEND=off` until you have a model or a key;
  - set `V2R_FORMS=tirads-acr-2017,lungrads-2022` to see both systems.
- [ ] Install, start the database, start the app:

  ```bash
  make setup
  make db
  make run
  ```

- [ ] Open <http://localhost:8000>. The API documentation is at <http://localhost:8000/docs>.

| `make` target | Plain commands |
| --- | --- |
| `make setup` | `uv sync --all-extras`, `uv run --all-extras pre-commit install`, `npm --prefix ui ci`, `npm --prefix ui run build` |
| `make db` | `docker compose up -d --wait postgres` |
| `make run` | `PYTHONPATH=backend uv run --all-extras python -m app.manage migrate`, then `uv run --all-extras uvicorn app.main:app --app-dir backend --reload --port 8000` |
| `make check` | the five commands under `check:` in the [Makefile](../Makefile) |

`uv sync --all-extras` downloads about 2 GB of CUDA libraries. Without a GPU, replace
`--all-extras` with `--extra dev --extra asr-cpu` in the plain commands.

Docker names its containers and data after the folder. Two clones in folders with the same name share
one database: give the second folder another name, or set `COMPOSE_PROJECT_NAME`.

If a step fails, see [Troubleshooting](operations.md#troubleshooting).

## Do one case

- [ ] Create an account (sign-up is open while `V2R_ENV=dev`) and answer the consent page. The app
  works the same if you decline both.
- [ ] **Tạo ca mới**, PID `24010502`, TI-RADS, **Tạo và mở**.
- [ ] Type the lines of script 1 in [three-templates.md](manual-tests/three-templates.md) and compare
  with its expected result.
- [ ] Correct one value, **Hoàn tất**, look at the print view.
- [ ] Open a Lung-RADS case. With the LLM off its fields stay empty: only TI-RADS has rules
  ([ADR 0012](adr/0012-rads-form-packs-llm-only.md)). Add a nodule by hand and watch the category.
- [ ] Optional: turn on an LLM and speech ([operations](operations.md#language-model)) and dictate.

## Understand it

- [ ] [architecture.md](architecture.md): how a dictated line becomes a report
- [ ] [domain-glossary.md](domain-glossary.md): the medical words in the code
- [ ] [codebase-map.md](codebase-map.md): where each thing lives
- [ ] `backend/app/services/rads/base.py`: the interface between shared code and a RADS system
- [ ] [CONVENTIONS.md](CONVENTIONS.md): the rules a review checks
- [ ] [handover.md](handover.md): what is open or known to be wrong

## Change it

- [ ] `make check`, `npm --prefix ui test` and `npm --prefix ui run build` pass on a clean checkout.
- [ ] `make ui-dev` serves the UI with hot reload on <http://localhost:5173>, next to `make run`.
- [ ] Break something on purpose, for example import `app.domain.tirads` in a file of
  `backend/app/domain/lungrads/`, and see which test catches it. Undo it.
- [ ] Follow [CONTRIBUTING.md](../CONTRIBUTING.md) for the first pull request.
