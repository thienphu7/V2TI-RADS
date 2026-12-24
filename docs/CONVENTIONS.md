# Voice2RADS Engineering Standards

## 1. Purpose and Scope

This document defines the engineering standards for the Voice2RADS repository. It applies to every contributor and every change merged into `main`; non-compliant code is not merged.

**Core principles**

1. **One way to do one thing.** Once a tool or pattern is chosen here, it MUST be used consistently. To change it, open a PR against this document first.
2. **Automate enforcement.** Formatting, linting, type checks and tests run in pre-commit and CI. Code review focuses on logic and design.
3. **Small, frequent changes.** A PR SHOULD stay under ~400 changed lines.
4. **The SLM extracts, the rules decide.** The SLM only extracts features; TI-RADS points and levels are always computed by the rule engine.

**Language policy**

| Artifact | Language |
| --- | --- |
| Code identifiers, comments, docstrings | English |
| Branch names, commits, PRs, reviews | English |
| JSON fields, enums, API paths | English, following the ACR TI-RADS lexicon |
| README and `docs/` | English |
| Physician-facing UI text and validation messages | Vietnamese |
| SLM prompts and synthetic transcripts | Vietnamese, matching the clinical input |

**Governance.** The authoritative copy lives at `docs/CONVENTIONS.md`. Changes go through a normal PR with the standard 1-approval rule.

## 2. Repository Structure

A single repository, `voice2rads`, organized by responsibility rather than by person. New top-level directories MUST NOT be added without updating this section.

```
voice2rads/
├─ .github/
│  ├─ workflows/ci.yml          # lint, type check and tests on every PR
│  └─ PULL_REQUEST_TEMPLATE.md
├─ backend/
│  ├─ app/
│  │  ├─ main.py                # FastAPI app factory, routers, middleware
│  │  ├─ core/                  # config.py, logging.py, errors.py
│  │  ├─ api/v1/                # routers: transcriptions.py, reports.py, health.py
│  │  ├─ schemas/               # Pydantic request/response models
│  │  ├─ services/              # pipeline orchestration: asr → extract → assess → render
│  │  ├─ domain/tirads/         # scoring, rules, validation (pure Python, no I/O)
│  │  ├─ adapters/
│  │  │  ├─ asr/                # phowhisper.py, whisper.py, fake.py
│  │  │  ├─ slm/                # ollama.py, fake.py
│  │  │  ├─ patients/           # local.py: patient directory by PID (ADR 0008)
│  │  │  └─ storage/            # tables.py, sql.py (SQLAlchemy Core), migrations.py
│  │  ├─ ontology/              # loads data/forms/tirads-acr-2017/ontology.yaml, generates schemas and prompts
│  │  ├─ prompts/               # extraction/v2/system.template.md (+ generated system.md)
│  │  ├─ messages/vi.py         # all physician-facing text
│  │  └─ manage.py              # python -m app.manage migrate | reset-demo
│  ├─ migrations/               # Alembic revisions; the only place the schema changes
│  └─ tests/                    # unit/, integration/, fixtures/
├─ ui/                          # React + Vite app, built to ui/dist and served by FastAPI
├─ video/                       # source and render script of the landing-page intro film (output in ui/public/media)
├─ data/
│  ├─ ontology/                 # tirads.yaml: the ACR TI-RADS knowledge everything derives from
│  ├─ schemas/                  # tirads_extraction.schema.json, tirads_rules.json, tirads_assessment.schema.json (all generated)
│  ├─ synthetic/                # synthetic transcripts + gold labels (JSONL)
│  └─ templates/                # report templates
├─ eval/                        # evaluation scripts and results/
├─ notebooks/                   # experiments; never imported by app/
├─ docs/                        # CONVENTIONS.md, api.md, workflow.md, adr/; assets/ and contribution-data/ for the README
├─ scripts/                     # repository scripts that are not part of the app (generate_contributions.py)
├─ docker/  docker-compose.yml
├─ pyproject.toml  uv.lock  alembic.ini  .pre-commit-config.yaml
└─ .env.example  Makefile  README.md
```

**Layering rules** (imports flow one way):

- `api` → `services` → `domain`. `services` reach `adapters` only through interfaces.
- `domain/tirads` is pure Python: no FastAPI, file or network I/O.
- `adapters` implement `AsrEngine`, `SlmClient`, `ReportStore` and `PatientDirectory`; switching PhoWhisper/Whisper, Ollama/vLLM or one PostgreSQL server for another is a configuration change, not a code change.
- `ui/` talks to the backend over HTTP only (REST under `/api/v1` plus the dictation WebSocket); it never imports backend code. In production the built `ui/dist` is served by FastAPI, so one process serves API and UI.

**Never committed:** `.env`, model weights, audio files, notebook outputs, `__pycache__`, `.venv`. These are covered by `.gitignore`; large files are shared via the team drive.

The team follows GitHub Flow with an integration branch: `main` holds production releases only and `develop` collects finished, tested work. All work lands in `develop` through short-lived branches merged by pull request; `develop` is merged into `main` by a release PR.

**Branch protection on `main` and `develop`**

- Direct pushes, force pushes and deletion are blocked; CI must pass.
- PRs into `develop` and the release PR into `main` use **Create a merge commit**. Merged branches are kept for history and are not reused; new work starts from `develop`.

**Branch naming:** `<type>/<short-description>` — lowercase, kebab-case, English, ~50 characters max. GitHub issues are not required; the PR description carries the context of the change.

| Type | Purpose | Example |
| --- | --- | --- |
| `feat` | New functionality | `feat/phowhisper-adapter` |
| `fix` | Bug fix | `fix/wrong-tr4-boundary` |
| `refactor` | Restructuring without behavior change | `refactor/split-report-service` |
| `test` | Tests only | `test/rule-engine-cases` |
| `docs` | Documentation | `docs/api-contract` |
| `chore` | Tooling, CI, dependencies, Docker | `chore/setup-ci` |
| `data` | Synthetic data, schemas, templates | `data/synthetic-batch-2` |
| `exp` | Prompt/model experiments; may not be merged | `exp/qwen25-fewshot` |

**Commit messages** follow [Conventional Commits](https://www.conventionalcommits.org/): imperative mood, subject line ≤ 72 characters, no trailing period.

```
<type>(<scope>): <summary>

<body: why the change was made>
```

## 4. Python Coding Standards

Python 3.11 (pinned in `.python-version`) with `uv` for dependencies, `ruff` for formatting and linting (line length 100), `mypy` for type checking and `pytest` for tests, all configured in `pyproject.toml`. `make check` runs the full suite locally; install hooks once with `uv run pre-commit install`.

**Naming**

| Element | Convention | Example |
| --- | --- | --- |
| Modules, packages, files | `snake_case` | `conflict_checker.py` |
| Functions, variables, parameters | `snake_case`; functions start with a verb | `compute_tirads_score()` |
| Classes, Pydantic models, exceptions | `PascalCase`; exceptions end in `Error` | `NoduleFeatures`, `AsrTimeoutError` |
| Constants | `UPPER_SNAKE_CASE` | `MAX_AUDIO_SECONDS = 300` |
| Booleans | `is_`, `has_`, `should_` prefix | `has_conflict` |
| Private members | leading `_` | `_normalize_size()` |
| Interfaces (`Protocol`) | plain noun, no `I` prefix | `AsrEngine`, `SlmClient` |

- Quantities carry their unit: `size_mm`, `duration_ms`, `timeout_s`.
- No abbreviations except `asr`, `slm`, `tirads`, `id`, `url`, `api`, `json`, `ui`.
- No generic names such as `data`, `temp`, `result2`, `utils.py` or `helpers.py`.

**Code rules**

- All public functions MUST have full type hints; `Any` is not allowed in `domain/`.
- Data crossing a boundary (API, SLM, files, layers) MUST be a Pydantic model or frozen dataclass, never a bare `dict`.
- Discrete values use `StrEnum`, not string literals.
- Use absolute imports from `app.`; keep functions short (~40 lines) and nesting shallow.
- No commented-out code, no `print()`, no experiments inside `app/`.

**Errors, logging and configuration**

- Domain errors subclass `AppError` (`app/core/errors.py`) and carry a stable `code`. A single exception handler in `main.py` maps them to HTTP; services never raise `HTTPException`.
- Bare `except:` and swallowed exceptions are forbidden; re-raise with `raise ... from err`.
- Use `logging.getLogger(__name__)` with JSON output; every record starts with `ts` (UTC ISO 8601 with milliseconds, `2026-11-02T07:16:00.123Z`) and includes the `request_id`.
- Configuration comes from one `Settings` class (pydantic-settings) with the `V2R_` prefix. No hard-coded URLs, paths, model names or thresholds; every new variable goes into `.env.example`.
- Endpoints are `async`; blocking model inference runs in a thread pool, and outbound HTTP uses a shared `httpx.AsyncClient` with timeouts.

**Physician-facing text** is imported only from `app/messages/` (`vi.py` for every form, `<system>.py` for one; domain labels and constraint messages originate in the ontology and are exposed there) and is referenced by code (e.g. `MSG["TR_MISMATCH"]`), never inlined in logic. This covers validation messages, audit-trail summaries (`AUDIT`), evidence labels (`EVIDENCE`) and UI status text (`ASR_ENGINE`). Vietnamese that is not a message may stay in code: dictation vocabulary the parser matches, the report wording composed by `domain/tirads/render.py`, SLM prompts, and demo seed data. `tests/unit/test_messages_location.py` lists these files and fails on any other inline Vietnamese.

## 5. Comments and Docstrings

Comments and docstrings are written in English and explain **why**, not **what**. Well-named code does not need line-by-line comments.

- Every module, class and public function MUST have a Google-style docstring (`ruff` rule `D` enforces this).
- Comment non-obvious decisions: thresholds, workarounds, trade-offs.
- Every clinical rule MUST cite its source in the ACR TI-RADS guideline.
- Do not restate the code, leave commented-out code, or add authors and dates (Git tracks them).
- `TODO` comments MUST include an owner: `# TODO(minh): handle bilateral nodules`.

```python
def compute_tirads_score(features: NoduleFeatures) -> TiradsAssessment:
    """Compute ACR TI-RADS points and level for one nodule.

    Points are always derived from extracted features, never from the
    SLM output or the level the physician dictated.

    Args:
        features: Features of a single nodule. Unmentioned features are None.

    Returns:
        Per-category points, total, TR level and missing features.

    Raises:
        InvalidFeatureError: If a value is outside the ACR lexicon.
    """
```

## 6. API Design

The API is REST/JSON on FastAPI under `/api/v1`. The contract is agreed in `docs/api.md` and the generated OpenAPI spec (`/docs`) before UI and backend work proceed in parallel.

**Resource naming**

- Plural, lowercase, kebab-case nouns: `/transcriptions`, `/reports`. No verbs in paths (`/extract-entities`, `/speech-to-text`).
- Non-CRUD actions are sub-resources: `POST /reports/{report_id}/validation`.
- Path parameters end in `_id`.

**MVP endpoints**

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/transcriptions` | Audio (multipart) → transcript |
| `POST` | `/api/v1/extractions` | Text → raw SLM extraction (`tirads_extraction` schema) |
| `POST` | `/api/v1/reports` | Full pipeline: audio or text → extraction + assessment |
| `GET` | `/api/v1/reports/{report_id}` | Retrieve a report |
| `POST` | `/api/v1/reports/{report_id}/validation` | Re-run the rule engine after physician edits |
| `GET` | `/api/v1/health` | Liveness and loaded models |
| `GET` | `/api/v1/version` | App, ASR model, SLM model, prompt, schema and rules versions |

**Payload conventions**

- JSON fields are `snake_case`. Request/response models are named `<Resource>Create` / `<Resource>Read`.
- Successful responses return the resource itself — no `{"data": ...}` or `{"success": true}` wrappers.
- Timestamps are ISO 8601 UTC (`2026-11-02T07:16:00Z`); IDs are UUID strings; units are in field names (`size_mm`).
- **`null` means "not mentioned by the physician"** and MUST never be replaced by a guessed default — it drives the missing-feature prompts.
- Every response carries an `X-Request-ID` header matching the logs.

**Error format** (all endpoints):

```json
{
  "error": { "code": "AUDIO_TOO_LONG", "message": "Audio exceeds 300 seconds", "details": {} },
  "request_id": "3f0c9b9e-..."
}
```

| HTTP | Meaning | Example `code` |
| --- | --- | --- |
| 400 | Invalid business input | `EMPTY_TRANSCRIPT` |
| 404 | Resource not found | `REPORT_NOT_FOUND` |
| 413 / 415 | Audio too large / unsupported format | `AUDIO_TOO_LONG`, `UNSUPPORTED_AUDIO_FORMAT` |
| 422 | Schema validation failed | `VALIDATION_ERROR` |
| 502 | Model output violates the contract after retry | `SLM_INVALID_OUTPUT` |
| 503 / 504 | Model not ready / timed out | `MODEL_NOT_READY`, `SLM_TIMEOUT` |

TI-RADS inconsistencies are **not** HTTP errors: the report returns 201 and lists them in `issues`.

**Versioning:** additive optional fields are allowed in `v1`; renaming, removing or retyping a field requires `v2`. Any change to `app/schemas/` or `data/forms/tirads-acr-2017/schemas/` MUST update `docs/api.md`.

## 7. AI Components, Schemas and Rule Engine

Prompts, schemas and rules are treated as code: versioned, tested and measured. Every generated report MUST record the ASR model, SLM model, prompt version, `schema_version` and `rules_version` it used.

**Pipeline responsibilities**

1. ASR converts audio to text without altering content.
2. The SLM extracts features into `tirads_extraction.schema.json`; unmentioned features stay `null`, and each value carries its verbatim `evidence`.
3. The rule engine (`domain/tirads`, driven by the ontology `data/forms/tirads-acr-2017/ontology.yaml`) produces `tirads_assessment.schema.json`: points, TR level, recommendation, missing features and issues.
4. The final report is rendered from a template; the SLM never writes the conclusion.

**Schemas**

- The extraction schema is generated from the ontology (`make ontology`); Pydantic models in `app/schemas/` MUST match it, verified by a test.
- Enum values follow the ACR TI-RADS lexicon in English `snake_case` (e.g. `composition`: `cystic`, `spongiform`, `mixed_cystic_solid`, `solid`). Values, their Vietnamese phrases and the mapping from dictation to enums live in the ontology (`data/forms/tirads-acr-2017/ontology.yaml`, owned by SV1); prompts, schemas, the normalizer and the benchmark are generated from it (see `docs/ontology.md`, ADR 0004).
- Additive changes bump the minor version; renaming or removing fields bumps the major version.

**Prompts and SLM calls**

- Prompts are templates in the form pack, `data/forms/<form_id>/prompts/<task>/v<N>/` (`system.template.md`), filled with the ontology vocabulary (for TI-RADS a rendered copy is kept in `system.md`); never inline strings. A changed prompt becomes a new version, selected via `V2R_PROMPT_EXTRACTION_VERSION`.
- Few-shot examples come from the train split only.
- `temperature = 0` with structured JSON output. Output is validated against the schema; on failure, retry once with the error, then return `SLM_INVALID_OUTPUT`.
- Scores or TR levels stated by the SLM are never used.

**Rule engine**

- Points, TR thresholds, FNA/follow-up sizes and value constraints come from the ontology, not hard-coded values.
- The reported TR level is the one computed from the points, unless the physician has confirmed reading another level (`nodules.N.physician_tirads`): that level is reported and drives the recommendation, the points-based level is kept as `computed_level`, and a `TR_PHYSICIAN_LEVEL` warning states the difference. A level heard in the dictation is a suggestion like any other: until it is confirmed it is only compared (`TR_MISMATCH` blocks signing when the nodule is complete, `TR_MISMATCH_PROVISIONAL` warns otherwise), and Hoàn tất confirms it with the other pending suggestions (decision, owner, 2026-12-02).
- Each check emits an issue with a stable `code` (e.g. `MISSING_FEATURE`, `TR_MISMATCH`, `CYSTIC_NOT_ANECHOIC`), a `severity` (`error`/`warning`/`info`) and a message key in `messages/vi.py`.
- Each check is a small, order-independent function with at least one passing and one failing test.

**Synthetic data and evaluation**

- Records are JSONL with `id` (`syn-0001`), `transcript`, `expected`, and `meta` (`generator`, `model`, `created_at`, `reviewed_by`, `split`).
- The train/dev/test split (60/20/20) is fixed once; only reviewed records enter `test`.
- Benchmarks live in `eval/asr/` and `eval/slm/` (`make bench-check`, `make bench`, `make bench-score`). Raw outputs stay off the repo; a reviewed summary is committed as `eval/results/<date>-<topic>.md` (e.g. `2026-11-03-asr-benchmark.md`), covering per-field accuracy, TR accuracy, WER and p50/p95 latency as relevant.
- Any PR changing a prompt, model or rule MUST include a before/after eval table.
- Notebooks live in `notebooks/`, are stripped of outputs (`nbstripout`), and reusable code moves into `app/`.

## 8. Testing, CI and Environment

CI MUST be green to merge, and it runs without a GPU: ASR and SLM are replaced by deterministic fake adapters (`fake.py`).

**Testing**

- `backend/tests/` mirrors `app/` (e.g. `tests/unit/domain/tirads/test_scoring.py`).
- Test names describe behavior: `test_anechoic_nodule_reported_as_tr4_raises_issue`.
- Three tiers: `unit` (no I/O, < 5 s), `integration` (API with fake adapters), `model` (real models, marked `@pytest.mark.model`, excluded from CI).
- Every bug fix starts with a test that reproduces it.

**Database** (ADR 0006)

- PostgreSQL is the only database of every deployment. Queries use SQLAlchemy Core and stay portable, so unit tests run on in-memory SQLite built by the same migrations.
- The schema changes only through an Alembic revision in `backend/migrations/` (`uv run alembic revision --autogenerate`, then review it by hand). The app never creates or alters tables; it refuses to start on an outdated schema. A merged migration is never edited: fix it with a new one.
- `backend/tests/integration/test_storage.py` runs on PostgreSQL when `V2R_TEST_DATABASE_URL` is set; CI sets it with a `postgres` service.

**CI pipeline** (`.github/workflows/ci.yml`, on every PR and push to `main`): `ruff format --check` → `ruff check` → `mypy` → `pytest -m "not model"` with coverage → schema/Pydantic consistency check.

**Environment**

- `make setup`, `make run` (API + built UI), `make ui-dev` (Vite dev server with hot reload, proxied to the API), `make ui-build`, `make video` (re-render the landing-page film), `make up` (Docker Compose: api with the UI and local ASR, postgres, and ollama for the SLM), `make db`, `make migrate`, `make reset-demo`, `make pgadmin` (development only), `make check`, `make ontology`, `make bench-check` / `make bench` / `make bench-score`. Every routine command lives in the `Makefile`.
- `uv sync` is only needed after dependencies change; daily runs use `make run` or `make up`.
- Default ports: API and UI `8000`, Vite dev server `5173`, Ollama `11434`, PostgreSQL `5432`, pgAdmin `5050`. Docker publishes every port on `127.0.0.1` only.
- A new clone MUST run the demo with fake adapters in under 10 minutes by following the README.
- Secrets and API keys stay in local `.env` and GitHub Secrets; `.env.example` holds placeholders only. A leaked key is revoked immediately.
