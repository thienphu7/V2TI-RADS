# Voice2TI-RADS

Voice-to-structured thyroid ultrasound reporting for a second screen next to the ultrasound
machine: the physician dictates in Vietnamese, a local ASR model transcribes, findings are
extracted into the ACR TI-RADS structure, the report fills in, missing or conflicting items are
flagged, and the physician confirms, previews and prints. It assists; the physician decides.

Everything runs on the local machine: audio, transcripts and reports never leave it.

## Quick start

### Docker (recommended)

```bash
cp .env.example .env       # set POSTGRES_PASSWORD, ZIPFORMER_HOST_DIR / PHOWHISPER_HOST_DIR (and V2T_PORT if 8000 is taken)
make up                    # docker compose up -d --build: API + UI + local ASR + PostgreSQL + Ollama
```

Open http://localhost:8000 (or your `V2T_PORT`) in Chrome or Edge. The first build downloads
the CUDA libraries (~2 GB); later starts take seconds. Requires Docker Desktop with WSL2 and an
NVIDIA driver on Windows. `make down` stops it; cases persist in the `pgdata` volume.

### Database

Patients, cases, the audit trail and custom templates live in PostgreSQL ([ADR 0006](docs/adr/0006-postgresql-database.md)).
`make up` runs it as the `postgres` service (pinned image, named volume `pgdata`, health check,
published on `127.0.0.1:${POSTGRES_PORT:-5432}` only); the API waits until it is healthy and
applies the Alembic migrations before it starts. In production, point `V2T_DATABASE_URL` at a
managed or dedicated PostgreSQL and run `make migrate` (or the image's start command) against it.

```bash
make pgadmin               # pgAdmin 4 on http://localhost:5050 (development only)
make migrate               # apply pending migrations (Docker does this on start)
make reset-demo            # empty the database and reseed the demo patients
uv run alembic revision --autogenerate -m "add x"   # new migration after editing tables.py
```

pgAdmin logs in with `PGADMIN_EMAIL` / `PGADMIN_PASSWORD` from `.env`; the database is already
registered under *Voice2TI-RADS* and asks for `POSTGRES_PASSWORD` the first time (tick *Save
password*). It is never started by `make up`. Passwords in `.env` must be URL-safe (letters,
digits, `-`, `_`, `.`) because the API builds its database URL from them.

While editing code, use `make dev` instead of `make up`. It runs the same image with `backend/`,
`data/` and `ui/dist` mounted from the checkout: Python and data edits restart the server
within seconds (the ASR models reload too), UI edits show after `make ui-build` and a browser
refresh. Rebuild only when dependencies change. `make up` switches back to the baked image.

### Local

```bash
make setup                 # once: uv sync --all-extras, pre-commit hooks, build the UI
cp .env.example .env       # then set V2T_ASR_ZIPFORMER_DIR / V2T_ASR_PHOWHISPER_DIR and the passwords
make db                    # PostgreSQL in Docker (or point V2T_DATABASE_URL at your own server)
make run                   # migrations, then API + UI on http://localhost:8000 (API docs at /docs)
make ui-dev                # optional: hot-reload UI on http://localhost:5173
```

`uv sync` is only needed again when dependencies change. Use `make run` / `make check` (they
pass `--all-extras`): a plain `uv run` or `uv sync` removes the ASR extras from the venv, and the
next `uv sync --extra asr` reinstalls them.

The first start seeds a fictional patient registry and two earlier studies (`V2T_SEED_DEMO`);
`make reset-demo` empties the database and restores them without restarting the app.

### SLM for findings extraction (optional)

A small language model reads the transcript in the background and fills the findings the
rules left empty (useful on noisy ASR text). It never changes the transcript, a value the
rules read, a physician's choice or the TI-RADS score. It runs on a local Ollama server:

```bash
ollama pull qwen3.5:4b      # local run (Ollama 0.40.15); Docker: docker compose exec ollama ollama pull qwen3.5:4b
```

In Docker the `ollama` service publishes port 11434, so quit an Ollama app running on the
host (and remove it from start-up). To reuse the host's models instead of downloading them
again, set `OLLAMA_MODELS_DIR` in `.env` to the host's model folder (its `OLLAMA_MODELS`); the
`ollama` CLI and the SLM benchmark then talk to the container on localhost:11434.

Set `V2T_SLM_BACKEND=ollama` and `V2T_SLM_MODEL` in `.env` (`off` disables it). The app sends
exactly the request the SLM benchmark measures (same prompt, few-shot cases, schema and
options; the version is logged at start-up), so switching to the model the benchmark picks is
a one-line change. The SLM shares the GPU with PhoWhisper: on a 4 GB card prefer a model of
≤ 2 GB or the Nhanh (CPU) ASR mode.

### ASR models (optional)

The app runs without models (typed transcript, demo patients); the microphone is enabled once an
engine is ready. Point `.env` at the local models produced by `eval/asr/`:

| Mode | Setting | Folder |
| --- | --- | --- |
| Nhanh (Zipformer, CPU) | `V2T_ASR_ZIPFORMER_DIR` | `g-group-ai-lab/gipformer1.5-68M-rnnt` (MIT) at a pinned revision: `eval/asr/download.py --only gipformer1.5-68m` (encoder/decoder/joiner `.onnx`, `tokens.txt`, `bpe.model`; ADR 0010) |
| Tối ưu (PhoWhisper, GPU) | `V2T_ASR_PHOWHISPER_DIR` | CTranslate2 export of `vinai/PhoWhisper-large` (`eval/asr/convert.py`) |

Both models are loaded at start-up and kept in memory (~4.5 GB RAM, ~2 GB VRAM), so switching
between Nhanh and Tối ưu is instant, even mid-dictation. PhoWhisper-large takes ~20 s to load the
first time. Set `V2T_ASR_KEEP_LOADED=false` to keep only the active model on smaller machines.

## Demo patients

**Tạo ca mới** asks for the patient's PID; name, gender and date of birth come from the patient
directory ([ADR 0008](docs/adr/0008-patient-directory-by-pid.md)). Until the hospital system is
connected, the directory is this database, seeded with 20 fictional patients:

| PID | Patient (fictional) | Note |
| --- | --- | --- |
| 24010501 | Nguyễn Thị Lan | Earlier printed study (Lịch sử khám), 6 months ago |
| 24010503 | Lê Thị Hoa | Earlier printed study, 1 year ago |
| 24010502, 24010504 – 24010520 | Trần Văn Minh, Phạm Quốc Bảo, … | No earlier study |

An unknown PID can be registered from the dialog while `V2T_PATIENT_REGISTRATION=true` (set it
to `false` in production).

Workflow: **Tạo ca mới** → type the PID → **Tạo và mở** → choose Nhanh or Tối ưu → turn on the microphone (or F9) → dictate → watch the transcript and
report → click a choice to confirm or correct a finding → check the reminders → **Hoàn tất** →
A4 preview → **In báo cáo** (status becomes **Đã in**).

## How it works

`Audio → VAD → ASR → transcript → rule-based extraction (+ SLM in the background, gaps only) →
findings (suggested / confirmed / missing) → ACR TI-RADS scoring → report from template →
completeness checks`

- Extraction (`backend/app/domain/dictation/`) re-reads the whole transcript after each
  utterance, so corrections and edited lines are handled; every suggestion keeps the transcript
  line and the lexicon rule that produced it (shown under each finding).
- Physician choices are stored as overrides and are never replaced by later dictation.
- The SLM (`backend/app/services/slm.py`) runs after dictation pauses, one job at a time; its
  answer is stored with the case for that exact transcript and merged only into empty findings
  (`domain/dictation/slm_merge.py`), labelled "AI" for the physician to confirm.
- ACR TI-RADS knowledge lives in one ontology, `data/ontology/tirads.yaml`: points, levels,
  FNA / follow-up thresholds, field values and labels, dictation phrases, constraints and
  inference rules. Scoring, the dictation normalizer, the checks, the SLM prompt, the extraction
  schema and the SLM benchmark are all derived from it (`make ontology`, see
  [docs/ontology.md](docs/ontology.md)). A TI-RADS level the physician states is compared, never used.
- Department FNA rules stricter than ACR (TR5 always, TR4 at the isthmus or against the capsule;
  ADR 0005) are on by default; `V2T_DEPARTMENT_RULES=off` gives pure ACR TI-RADS 2017.
- Department dictation conventions (ADR 0007): the isthmus is given in mm only, with no
  default sentence; "phá vỡ vỏ bao" is extra-thyroidal extension (and counts as against the
  capsule for FNA); "nốt tăng âm (lấm tấm) không kèm đuôi sao chổi lớn" is punctate foci and
  "nốt tăng âm kèm đuôi sao chổi lớn" is the comet-tail artifact alone.
- Normal phrases the physician did not dictate ("Hiện không thấy hạch bệnh lý") are shown as
  unconfirmed defaults until confirmed: not mentioned is not normal.
- Templates (`data/templates/`) define the description blocks and default phrases; physicians
  can save their own variants from the UI.

## Known limitations

- Rule-based extraction is tuned on the synthetic scripts; unusual phrasing is missed and left
  to the SLM, which may still miss it. The SLM is `qwen3.5:4b`, best on clean text in the SLM
  benchmark (`eval/results/2026-11-07-slm-benchmark.md`); on a 4 GB GPU Ollama runs part of it
  on the CPU, which is slow.
- Nodules are numbered in dictation order; editing the transcript so that nodules reorder can
  attach earlier overrides to a different nodule.
- VAD is Silero (energy-based without faster-whisper); a line ends after a 1.0 s pause, and
  continuous speech is cut at 12 s, sometimes inside a measurement.
- The microphone path was tested in the browser with a recording fed into the audio pipeline;
  a real microphone was not available in the test environment.
- No image analysis: reminders only reflect what was dictated, typed or confirmed.
- Address and phone numbers in `data/templates/report_header.json` are placeholders; the logo is
  `ui/public/assets/logo.svg`.
- No login, roles, HIS/RIS/PACS integration or multi-user locking (out of MVP scope).

## Repository layout

See [docs/CONVENTIONS.md](docs/CONVENTIONS.md) §2 for the structure and team conventions, and
[docs/api.md](docs/api.md) for the API.

| Path | Purpose |
| --- | --- |
| `backend/app/` | FastAPI app: API, services, domain (extraction, TI-RADS, report), adapters |
| `ui/` | React + Vite UI, built to `ui/dist` and served by the API — see `docs/adr/0002` |
| `video/` | Source and render script of the landing-page intro film — see `video/README.md` |
| `data/schemas/` | Extraction/assessment JSON schemas and TI-RADS rules |
| `backend/migrations/` | Alembic migrations of the PostgreSQL schema — see `docs/adr/0006` |
| `data/templates/` | Built-in report templates and the printed header |
| `eval/` | Evaluation scripts and results |
| `docs/` | Conventions, API contract, ADRs |

## Contributing

Read [docs/CONVENTIONS.md](docs/CONVENTIONS.md) before opening a PR. `make check` runs ruff,
mypy and the tests; `uv run pytest -m model` runs the real-model test (set `V2T_TEST_AUDIO`).
Unit tests use in-memory SQLite built by the same migrations; set `V2T_TEST_DATABASE_URL` (for
example to the `make db` database) to also run the storage tests on PostgreSQL, as CI does. They
work in a throwaway schema and leave the data alone.
