# Operations

Settings, database, speech, language model, deployment and what to do when something fails. Every
variable is described in [`.env.example`](../.env.example); this page explains the choices.

## Settings

All settings are environment variables with the prefix `V2R_`, read from `.env` or the environment
(`backend/app/core/config.py`). `V2T_` names from
before the rename of 2026-12-09 still work when no `V2R_` twin is set, and log a warning.

| Variable | Default in code | Purpose |
| --- | --- | --- |
| `V2R_ENV` | `dev` | `dev` opens sign-up and lets draft forms be signed; use another value in a hospital |
| `V2R_DATABASE_URL` | empty | `postgresql+psycopg://…`; Docker Compose builds it from `POSTGRES_*` |
| `V2R_FORMS` | `tirads-acr-2017` | Forms offered, comma-separated, the first is the default. `lungrads-2022` is a draft. `lungrads-2026` is provisional: not to be offered before the physicians confirm it ([ADR 0015](adr/0015-two-lung-rads-versions-side-by-side.md)). Reports of a form taken off the list still open, but the LLM no longer reads new dictation in them |
| `V2R_SEED_DEMO` | `true` | Fictional patients and two earlier studies on first start |
| `V2R_PATIENT_REGISTRATION` | `true` | Register an unknown PID from the dialog; `false` in production |
| `V2R_ASR_MODES` | `fast,accurate` | Modes offered. `fast` alone keeps all audio on the machine |
| `V2R_ASR_DEFAULT_ENGINE` | `fast` (`accurate` in `.env.example`) | Mode active at start |
| `V2R_ASR_ZIPFORMER_DIR` | empty | Model folder of Nhanh |
| `V2R_ASR_CLOUD_API_KEY` | empty | ElevenLabs key of Tối ưu |
| `V2R_ASR_KEEP_LOADED` | `true` | Keep the local engine in memory while Tối ưu is active, so switching is instant |
| `V2R_SLM_BACKEND`, `V2R_SLM_MODEL` | `off`, `qwen3.5:4b` | `ollama`, `openai` (any compatible API, needs `V2R_SLM_API_KEY`) or `off` |
| `V2R_SLM_MAX_PARALLEL` | `0` | Reports the LLM reads at the same time. `0` picks by backend: 4 for `openai`, 1 for `ollama` |
| `V2R_SLM_SOLE_SOURCE` | `true` | The LLM alone fills a TI-RADS draft; the rules only when it is off or failed |
| `V2R_DEPARTMENT_RULES` | `true` | Department FNA rules ([ADR 0005](adr/0005-department-fna-rules.md)); `off` is pure ACR |
| `V2R_AUTH_REQUIRED`, `V2R_SIGNUP_CODE` | `true`, empty | Sign-in; code for new accounts. Empty: sign-up only when `V2R_ENV=dev` |
| `V2R_AUTH_COOKIE_SECURE` | `false` | `true` behind HTTPS |
| `V2R_CONSENT_NOTICE` | `hospital` | `cloud_demo` says that audio and text go to an API |
| `V2R_VOICE_COMMANDS`, `V2R_VOICE_WAKE_WORD` | `true`, empty ("trợ lý ơi") | Voice commands, in the Nhanh mode only |
| `V2R_DICTATION_RESUME_S` | `30` | How long a dictation waits for a browser that lost its connection |
| `V2R_DEMO_MODE` | `false` | Banner, neutral header and watermark of the online demo |

## Start and stop

| Command | Does |
| --- | --- |
| `make up` | Everything in Docker: app, PostgreSQL, Ollama. The compose file asks for an NVIDIA GPU |
| `make dev` | The same with `backend/`, `data/` and `ui/dist` mounted, so Python and data edits restart the server; UI edits show after `make ui-build`. Rebuild (`make up`) only when dependencies change |
| `make down` | Stops either; data stays in the volumes |
| `make db`, then `make run` | PostgreSQL in Docker, the app on this machine |

In Docker the app is on `V2R_PORT` (8000 unless set). Compose publishes every port on `127.0.0.1` only.
Run one instance of the app: see [Kept in memory](architecture.md#kept-in-memory).

## Database

PostgreSQL holds patients, cases, the audit trail, templates, accounts, consents and voice profiles
([ADR 0006](adr/0006-postgresql-database.md)). The schema changes only by Alembic. `make up` and
`make run` apply pending migrations; the app refuses to start on an outdated schema.

```bash
make migrate               # apply pending migrations
make pgadmin               # pgAdmin on http://localhost:5050, development only
make reset-demo            # EMPTIES patients, cases, audit trail and templates, then seeds the demo
```

`make reset-demo` uses whatever `V2R_DATABASE_URL` names. Check it first.

For a new migration, edit `tables.py`, then review what this writes by hand:

```bash
uv run --all-extras alembic revision --autogenerate -m "add x"
```

pgAdmin signs in with `PGADMIN_EMAIL` and `PGADMIN_PASSWORD`, and asks for `POSTGRES_PASSWORD` once. The
database is already registered there under *Voice2RADS*; `make up` never starts pgAdmin.
Passwords go into a URL: use letters, digits, `-`, `_`, `.`.

**Backup.** The repository has no scheduled backup; the hospital deployment needs one. By hand:

```bash
docker compose exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" -Fc "$POSTGRES_DB"' > voice2rads.dump
```

Restore into an **empty** database, with the app stopped:

```bash
docker compose exec -T postgres sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < voice2rads.dump
```

The dump holds patient data: treat it like the database. A major PostgreSQL upgrade needs a dump and
a restore, not only a new image tag.

## Speech

| Mode in the UI | Engine | Audio | Set |
| --- | --- | --- | --- |
| Nhanh (`fast`) | gipformer1.5-68M on CPU, text appears live | Stays on the machine | `V2R_ASR_ZIPFORMER_DIR` (Docker: `ZIPFORMER_HOST_DIR`) |
| Tối ưu (`accurate`) | ElevenLabs `scribe_v2_medical`, text after stop | **Sent to the API** | `V2R_ASR_CLOUD_API_KEY` |

Get the local model at its pinned revision
([ADR 0010](adr/0010-fast-asr-engine-gipformer.md); setup in [eval/asr](../eval/asr/README.md)):

```bash
python eval/asr/download.py --models-dir <folder> --only gipformer1.5-68m
```

The folder holds the encoder, decoder and joiner `.onnx` files, `tokens.txt` and `bpe.model`. With both
set, Nhanh stays loaded and decodes a pass the API could not. Without either, the physician
types. PhoWhisper is no longer a mode of the app.

## Language model

The LLM reads the whole transcript once, after dictation ends. With `V2R_SLM_SOLE_SOURCE=true` its
answer is the only source of a draft's values ([ADR 0011](adr/0011-cloud-asr-and-slm-sole-source.md)).
If it is off or fails, TI-RADS falls back to its rules and other systems stay empty.

Up to `V2R_SLM_MAX_PARALLEL` reports are read at once; the others wait as "queued". A slow or hanging
request keeps one place until `V2R_SLM_TIMEOUT_S` and does not delay the rest while another place is
free. Raise the number only if the API's rate limit allows it, and keep 1 for a local model on one GPU.
The number in use is logged at start.

**An API** (what the KPI benchmark chose; the transcript leaves the machine):

```ini
V2R_SLM_BACKEND=openai
V2R_SLM_BASE_URL=https://api.openai.com/v1
V2R_SLM_MODEL=gpt-6-luna
V2R_SLM_REASONING_EFFORT=low
V2R_SLM_API_KEY=…
```

For Docker, set `SLM_DOCKER_BASE_URL` to the same address: Compose overrides `V2R_SLM_BASE_URL`.

**A local model** (nothing leaves the machine):

```bash
ollama pull qwen3.5:4b                              # app on this machine
docker compose exec ollama ollama pull qwen3.5:4b   # app in Docker
```

with `V2R_SLM_BACKEND=ollama`. The Docker service uses port 11434, so quit an Ollama app on the host.
`OLLAMA_MODELS_DIR` reuses the host's model folder. On a 4 GB GPU part of the model runs on the CPU, which
is slow. The app sends the same prompt, examples, schema and options as the SLM benchmark, and logs the
request version at start. The 2026-12-08 KPI benchmark measured the API
pipeline, not this one.

## Demo patients

With `V2R_SEED_DEMO=true` an empty database starts with 20 fictional patients:

| PID | Patient (fictional) | Note |
| --- | --- | --- |
| 24010501 | Nguyễn Thị Lan | Earlier printed study (Lịch sử khám), 6 months ago |
| 24010503 | Lê Thị Hoa | Earlier printed study, 1 year ago |
| 24010502, 24010504 – 24010520 | Trần Văn Minh, Phạm Quốc Bảo, … | No earlier study |

An unknown PID can be registered from the dialog while `V2R_PATIENT_REGISTRATION=true`.

## Deploying

**Hospital workstation**: `make up`, or the image with a managed PostgreSQL. Before real use:

- [ ] `V2R_ENV` is not `dev`; `V2R_SIGNUP_CODE` is set; `V2R_PATIENT_REGISTRATION=false`; `V2R_SEED_DEMO=false`
- [ ] HTTPS in front, `V2R_AUTH_COOKIE_SECURE=true`
- [ ] Audio and text stay local (`V2R_ASR_MODES=fast`, no LLM API), or the hospital has agreed to the
  APIs and the consent notice says so ([security and privacy](security-and-privacy.md#what-leaves-the-machine))
- [ ] The header in `data/templates/report_header.json` is right
- [ ] Backups run, and a restore was tried
- [ ] The open items in [handover.md](handover.md) are settled

**Online demo** (Cloud Run and Neon, fictional data): [deploy/cloudrun](../deploy/cloudrun/README.md).

**Going back**: start the previous image. Migrations are not reversed by that; if the newer version
added one, restore the backup taken before the upgrade.

## Watching it

- `GET /api/v1/health` answers when the process is up; `GET /api/v1/version` names the models.
- `GET /api/v1/asr/engines` (signed in) gives the state of each speech mode.
- Logs are JSON lines on standard output with a `request_id`, also sent back as `X-Request-ID`.
- Each case has an audit trail: `GET /api/v1/reports/{id}/events`.
- The edit rate, a board KPI, from signed cases:

  ```bash
  PYTHONPATH=backend uv run --all-extras python -m app.manage edit-rate
  ```

  Cases are grouped by speech engine and by the LLM that read them, Lung-RADS cases included. "none" means
  that no LLM answer was used.

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| Port 8000 is taken | Docker: set `V2R_PORT`. `make run`: stop the other program, the port is fixed in the Makefile |
| Port 5432 is taken | Change `POSTGRES_PORT` and the port in `V2R_DATABASE_URL` |
| "outdated schema" at start | `make migrate` |
| Password error from PostgreSQL | The volume keeps the password of its first start. Use that one, or change it inside PostgreSQL |
| Microphone button is disabled | No speech engine is ready: check the folder or key, then `GET /asr/engines` |
| `V2R_ONTOLOGY_PATH: … moved` in the log | `.env` names the old folder; the app reads the new one. Update the path |
| `V2T_…` or `V2R_LLM_…` in a warning | Old variable names: rename them |
| ASR libraries vanished from `.venv` | A plain `uv run` or `uv sync` removed them. Use `make`, or add `--all-extras` |
| "Using energy VAD" in the log | faster-whisper is missing: `uv sync --all-extras` |
| Ollama port 11434 is taken | Quit the Ollama app on the host |
| Reports wait long as "queued" when several end together | All places are taken: raise `V2R_SLM_MAX_PARALLEL` (API only) |
| LLM errors "rate limit reached" (HTTP 429) | Lower `V2R_SLM_MAX_PARALLEL`, or raise the limit at the provider |
| LLM errors with a local model | It is not pulled, or too slow: use a smaller model or raise `V2R_SLM_TIMEOUT_S` |
| Lung-RADS case stays empty after dictation | The LLM is off or failed; that form has no rules to fall back on |
| Lung-RADS case cannot be signed | Its pack is a draft: only `V2R_ENV=dev` or the demo may sign it |
