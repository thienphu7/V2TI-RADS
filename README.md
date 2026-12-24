<p align="center">
  <img src="docs/assets/branding/banner.svg" alt="Voice2RADS: Vietnamese dictation to a structured ACR TI-RADS thyroid ultrasound report, on the local machine" width="100%">
</p>

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-API%20%2B%20WebSocket-009688?logo=fastapi&logoColor=white">
  <img alt="React 18 + Vite 5" src="https://img.shields.io/badge/React%2018-Vite%205-61DAFB?logo=react&logoColor=black">
  <img alt="PostgreSQL 18" src="https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white">
  <img alt="Ollama local SLM" src="https://img.shields.io/badge/SLM-Ollama%20qwen3.5%3A4b-111111">
  <img alt="Runs offline" src="https://img.shields.io/badge/data-stays%20on%20the%20machine-2E7D32">
</p>

**Voice2RADS** is voice-to-structured thyroid ultrasound reporting for a second screen next to
the ultrasound machine: the physician dictates in Vietnamese, a local ASR model transcribes,
findings are extracted into the ACR TI-RADS structure, the report fills in, missing or
conflicting items are flagged, and the physician confirms, previews and prints. It assists; the
physician decides.

Everything runs on the local machine: audio, transcripts and reports never leave it.

<p align="center">
  <a href="#product-showcase"><b>Overview</b></a> ·
  <a href="#video-demo"><b>Video demo</b></a> ·
  <a href="#key-features"><b>Features</b></a> ·
  <a href="#system-architecture"><b>Architecture</b></a> ·
  <a href="#getting-started"><b>Getting started</b></a> ·
  <a href="#configuration-and-usage"><b>Guidance</b></a> ·
  <a href="#team-contribution-and-development-analytics"><b>Team contributions</b></a>
</p>

> [!NOTE]
> The product is built to run on a hospital workstation, offline. A separate online trial for
> willing testers (fictional data, SLM by API, no GPU) is set up by [deploy/cloudrun](deploy/cloudrun/README.md).
> The [video demo](#video-demo) and the [screenshots](#product-showcase) show the current `develop`
> branch; [Getting started](#getting-started) runs it locally in a few minutes.

<details>
<summary><b>Table of contents</b></summary>

- [Product showcase](#product-showcase)
  - [Video demo](#video-demo) · [End-to-end workflow](#end-to-end-workflow) · [The completed report](#the-completed-report) · [More screens](#more-screens)
- [Key features](#key-features)
- [Technology stack](#technology-stack)
- [System architecture](#system-architecture)
- [Application and data flow](#application-and-data-flow)
- [Project structure](#project-structure)
- [Getting started](#getting-started) · [Configuration and usage](#configuration-and-usage) · [Development and deployment](#development-and-deployment)
- [Known limitations](#known-limitations)
- [Team](#team)
- [Team contribution and development analytics](#team-contribution-and-development-analytics)
  - [Overview](#contribution-overview) · [Feature ownership](#feature-ownership-matrix) · [Traceability](#feature-to-contributor-traceability) · [Layers and features](#where-each-member-worked) · [Timeline](#development-timeline) · [Work categories](#contribution-by-work-category) · [Collaboration](#collaboration-and-code-review) · [Profiles](#individual-contribution-profiles) · [Key insights](#key-insights-for-mentor-evaluation)
- [Methodology and limitations](#methodology-and-limitations)
- [Further documentation](#further-documentation)

</details>

**Reading paths.**
*Mentors:* [video](#video-demo) → [workflow](#end-to-end-workflow) → [features](#key-features) → [contributions](#team-contribution-and-development-analytics) → [profiles](#individual-contribution-profiles).
*Users:* [workflow](#end-to-end-workflow) → [demo patients and workflow](#demo-patients-and-workflow).
*Developers:* [architecture](#system-architecture) → [stack](#technology-stack) → [structure](#project-structure) → [setup](#getting-started) → [development](#development-and-deployment).

---

## Product showcase

### Video demo

<a href="ui/public/media/voice2rads-intro.mp4" title="Play the 1:05 product demo (MP4)">
  <img src="docs/assets/demo/demo-video-thumbnail.jpg" alt="Play the Voice2RADS product demo video, 1 minute 5 seconds" width="100%">
</a>

The project's intro film (**1:05**, Vietnamese narration and captions) walks through a TI-RADS
case from dictation to the printed report, then a Lung-RADS case. After a short drawn opening, every
screen is the real app: a local instance driven with a synthetic dictation, fictional seed patients
and a mock physician account, with patient identifiers blurred. It is the same film the app plays
on its landing page (`#/`). Files: [MP4](ui/public/media/voice2rads-intro.mp4) ·
[WebM](ui/public/media/voice2rads-intro.webm) · [Vietnamese captions](ui/public/media/voice2rads-intro.vi.vtt) ·
[how it is made](video/README.md).

| Time | Chapter |
| --- | --- |
| 0:00 | An imaging department today: the physician dictates, a secretary types and asks again |
| 0:12 | A new case by PID, with the RADS system and the report template |
| 0:16 | **Step 1 · Dictate**: the microphone in Tối ưu mode; after the stop, medical speech recognition, then the language model fills the report |
| 0:27 | **Step 2 · Review**: ACR points and TR level, reminders, values from dictation confirmed by the physician |
| 0:37 | The same dictation for low-dose lung CT with Lung-RADS (category 4A) |
| 0:42 | **Step 3 · Confirm**: complete, the full A4 report, print |
| 0:52 | Measured on 38 recorded test cases: 2.5 % of fields edited, 16 s wait and 250 ₫ per case (p95) |
| 0:57 | What it does not do (no image analysis, no diagnosis) and the RADS systems in development |

<sub>GitHub only plays videos inline when they are uploaded as attachments; this repository keeps
the film in `ui/public/media/`, so the thumbnail opens the MP4 file (sign-in to the repository is
needed while it is private).</sub>

### End-to-end workflow

```mermaid
flowchart LR
    A["Create case<br/>by patient PID"] --> B["Dictate<br/>(mic, Vietnamese)"]
    B --> C["Speech API (Tối ưu)<br/>or local ASR (Nhanh)"]
    C --> D["LLM fills the draft<br/>(rules: evidence, fallback)"]
    D --> E["ACR TI-RADS scoring<br/>+ completeness checks"]
    E --> F["Physician reviews,<br/>confirms or corrects"]
    F --> G["Complete:<br/>A4 preview"]
    G --> H["Print<br/>(status: Đã in)"]
```

<table>
  <tr>
    <td width="33%" valign="top">
      <a href="docs/assets/screenshots/03-new-case-by-pid.png"><img src="docs/assets/screenshots/03-new-case-by-pid.png" alt="New case dialog: PID typed, patient name, sex, date of birth and earlier studies filled from the directory"></a>
      <b>1 · New case by PID.</b> The PID fills name, sex, date of birth and the number of earlier studies from the patient directory; the physician picks the template.
    </td>
    <td width="33%" valign="top">
      <a href="docs/assets/screenshots/04b-tirads-scale-and-findings.png"><img src="docs/assets/screenshots/04b-tirads-scale-and-findings.png" alt="Close-up of nodule 1: TR1 to TR5 scale with TR4 selected, 4 points, points per ACR category and dictated findings shown dashed"></a>
      <b>2 · Dictate and review.</b> Each line is extracted into findings; nodule 1 scores 2 + 2 + 0 + 0 + 0 = 4 points → TR4. Values from dictation are dashed until confirmed.
    </td>
    <td width="33%" valign="top">
      <a href="docs/assets/screenshots/08-workspace-dark-finalized.png"><img src="docs/assets/screenshots/08-workspace-dark-finalized.png" alt="Completed report in the dark theme: read-only, all reminders crossed out, Xem bản in button"></a>
      <b>3 · Complete.</b> Red reminders block <b>Hoàn tất</b>; a completed report is read-only (dark theme shown) and goes to the <a href="#the-completed-report">A4 preview and print</a>; the case becomes <i>Đã in</i>.
    </td>
  </tr>
</table>

<p align="center">
  <a href="docs/assets/screenshots/04-workspace-dictation.png"><img src="docs/assets/screenshots/04-workspace-dictation.png" alt="Reporting workspace, full size: nodule tabs with TR levels, TI-RADS scale TR1–TR5, points per ACR category, findings form, reminders and the live report" width="100%"></a>
  <br><sub><b>Reporting workspace</b> (current <code>develop</code>). Left: sections and nodules with their TR level, and the reminders (<i>Đề xuất bổ sung</i>). Centre: the TR1–TR5 scale, points per ACR category and the findings form. Right: the report as it will print; underlined phrases came from dictation.</sub>
</p>

### The completed report

The report below was produced by typing the 17-line dictation script of
[docs/manual-tests/three-templates.md](docs/manual-tests/three-templates.md) §1 into a case for
the fictional demo patient 24010501, confirming the suggestions and pressing **Hoàn tất**. The
right-hand image is Chrome's print rendering of the same page (print stylesheet, A4).

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/assets/screenshots/06-a4-preview.jpg"><img src="docs/assets/screenshots/06-a4-preview.jpg" alt="A4 preview in the app: header, patient block, diagnosis, technique, description per lobe, conclusion with TR4 and TR2 nodules and an ACR follow-up recommendation"></a><br><sub><b>A4 preview in the app</b>: two nodules (TR4 12 mm and TR2), lymph nodes, conclusion and the ACR follow-up schedule (1, 2, 3 and 5 years) generated from the findings.</sub></td>
    <td width="50%" valign="top"><a href="docs/assets/screenshots/07-print-output.jpg"><img src="docs/assets/screenshots/07-print-output.jpg" alt="Print output of the report, A4, without app controls"></a><br><sub><b>Print output</b>: toolbar hidden, serif report typography, signature block for the secretary and the physician.</sub></td>
  </tr>
</table>

### More screens

<details>
<summary><b>Landing page, case list, patient history, voice profile, consent and sign-in</b> (6 screenshots)</summary>

<table>
  <tr>
    <td width="50%" valign="top"><a href="docs/assets/screenshots/01-landing.jpg"><img src="docs/assets/screenshots/01-landing.jpg" alt="Landing page hero"></a><br><sub><b>Landing page</b> (<code>#/</code>): presents the product and plays the intro film.</sub></td>
    <td width="50%" valign="top"><a href="docs/assets/screenshots/02-case-list.png"><img src="docs/assets/screenshots/02-case-list.png" alt="Case list with status filters"></a><br><sub><b>Case list</b>: by PID, grouped by day, filtered by status (<i>Đang soạn / Chờ in / Đã in</i>), with earlier studies per patient.</sub></td>
  </tr>
  <tr>
    <td valign="top"><a href="docs/assets/screenshots/05-patient-history.png"><img src="docs/assets/screenshots/05-patient-history.png" alt="Patient ultrasound history drawer"></a><br><sub><b>Patient history</b>: earlier printed studies with their conclusions, opened from the workspace.</sub></td>
    <td valign="top"><a href="docs/assets/screenshots/09-audio-settings-voice-profile.png"><img src="docs/assets/screenshots/09-audio-settings-voice-profile.png" alt="Audio settings with microphone test and the voice profile enrollment script"></a><br><sub><b>Audio settings and voice profile</b>: microphone choice and test, command chime, and the ~60 s enrollment reading.</sub></td>
  </tr>
  <tr>
    <td valign="top"><a href="docs/assets/screenshots/10-voice-consent.jpg"><img src="docs/assets/screenshots/10-voice-consent.jpg" alt="Voice data consent page with two purposes"></a><br><sub><b>Voice-data consent</b>: a recorded decision per purpose, withdrawable at any time (ADR 0009).</sub></td>
    <td valign="top"><a href="docs/assets/screenshots/11-sign-in.jpg"><img src="docs/assets/screenshots/11-sign-in.jpg" alt="Sign-in page"></a><br><sub><b>Sign-in</b>: staff accounts; every API call except health, version and auth needs a session.</sub></td>
  </tr>
  <tr>
    <td colspan="2" valign="top"><sub><b>How these were captured.</b> A fresh instance of <code>develop</code> (SQLite file database, fictional seed patients, Nhanh engine loaded, Tối ưu engine not loaded) driven by headless Chrome at 1440×900. The SLM call timed out on the capture machine (4 GB GPU shared), so the findings in these screenshots come from the rules alone. The printed header comes from <code>data/templates/report_header.json</code>, whose address and phone numbers are placeholders.</sub></td>
  </tr>
</table>

</details>

## Key features

| Feature | What the physician gets | Built by ([evidence](#feature-to-contributor-traceability)) |
| --- | --- | --- |
| **Vietnamese dictation, on the machine** | Two ASR modes (Nhanh: gipformer1.5 Zipformer on CPU, live text; Tối ưu: ElevenLabs `scribe_v2_medical` API, text at stop), switchable mid-dictation; Silero VAD; TI-RADS vocabulary biasing | Phú · Cường · Hoàng |
| **LLM fills the draft** | Once the dictation ends, the language model (`gpt-6-luna` over the API, ADR 0011; a local `qwen3.5:4b` on Ollama as an option) reads the whole transcript and fills every field; its values wait for the physician's confirmation | Phú · Cường |
| **Rules for evidence and as fallback** | The rule-based extraction pairs nodules across readings, quotes the words behind a value, and fills the draft on its own when the model is off or fails | Phú · Cường |
| **ACR TI-RADS scoring from one ontology** | Points, TR level, FNA / follow-up thresholds and department FNA rules from `data/forms/tirads-acr-2017/ontology.yaml`; a level the physician states is compared, never used | Phú · Hoàng |
| **Reminders in three severities** | Red blocks completion, yellow should be added, grey is a note; normal phrases not dictated stay unconfirmed defaults | Phú |
| **Workspace with TR scale and in-place editing** | Nodule tabs with TR levels, points per category, click-to-confirm choices, the report editable where it is shown | Phú · Hoàng · Cường |
| **Cases by PID and study history** | New case from the PID through a patient directory; earlier printed studies one click away | Phú · Hoàng |
| **Completion, A4 preview and print** | A finalized report keeps its template version and extraction; printing is recorded | Phú · Cường · Hoàng |
| **Voice commands** | Wake word *"Trợ lý ơi"* + next / previous nodule, pause, resume, undo, preview, finish | Phú · Cường |
| **Voice profiles** | A 60-second enrollment reading proposes per-physician ASR corrections, with versioned profiles | Cường · Phú |
| **Accounts and voice-data consent** | Staff sign-in; recorded, withdrawable consent before any voice data is kept | Phú |
| **PostgreSQL with migrations** | Patients, cases, audit trail and templates in PostgreSQL; Alembic owns the schema | Phú |

## Technology stack

| Layer | Technology | Where |
| --- | --- | --- |
| Web UI | React 18, Vite 5, plain CSS (light and dark themes), Web Audio worklet (16 kHz PCM) | `ui/` |
| API | FastAPI (REST under `/api/v1` + dictation WebSocket), Pydantic v2, pydantic-settings | `backend/app/api`, `schemas`, `core` |
| Domain | Pure Python: dictation extraction, ACR TI-RADS scoring and validation, report rendering | `backend/app/domain` |
| Speech | sherpa-onnx (gipformer1.5-68M Zipformer, CPU), ElevenLabs speech-to-text API, Silero VAD (via faster-whisper) | `backend/app/adapters/asr` |
| Language model | Ollama 0.40.15 serving `qwen3.5:4b`, prompt generated from the ontology | `backend/app/adapters/slm`, `prompts/` |
| Knowledge | ACR TI-RADS ontology (YAML) → JSON schemas, rules, prompts | `data/forms/tirads-acr-2017/`, `backend/app/forms/tirads` |
| Storage | PostgreSQL 18, SQLAlchemy Core, Alembic (SQLite in unit tests) | `backend/app/adapters/storage`, `backend/migrations` |
| Tooling | uv, ruff, mypy, pytest, pre-commit, GitHub Actions, Docker Compose, Make | repository root |
| Evaluation | ASR, VAD, biasing and SLM benchmarks, full-stack oracle study | `eval/` |
| Intro film | HTML/CSS timeline rendered frame by frame with puppeteer-core + ffmpeg; VieNeu-TTS narration | `video/` |

## System architecture

```mermaid
flowchart TB
    subgraph Browser["Browser · second screen"]
        UI["React UI<br/>landing · case list · workspace · A4 preview"]
        MIC["Microphone → PCM worklet<br/>16 kHz mono"]
    end

    subgraph API["FastAPI process"]
        R["Routers<br/>reports · patients · templates · auth · consents<br/>voice profiles · enrollment · asr · health"]
        WS["Dictation WebSocket<br/>/reports/#123;id#125;/dictation"]
        S["Services<br/>reports · dictation · slm · auth · voice profiles · enrollment"]
        D["Domain (pure Python)<br/>extraction · voice commands · TI-RADS scoring · checks · report render"]
        O["Ontology loader<br/>tirads.yaml → schemas · rules · prompt"]
    end

    subgraph Adapters["Adapters"]
        ASR["ASR engines<br/>Zipformer (CPU) · ElevenLabs API · Silero VAD"]
        SLM["SLM client<br/>Ollama"]
        DB["Report store<br/>SQLAlchemy Core"]
        PD["Patient directory<br/>local (by PID)"]
    end

    PG[("PostgreSQL<br/>patients · reports · events · templates · accounts · consents · voice profiles")]
    OL["Ollama server<br/>qwen3.5:4b"]
    YAML[["data/forms/tirads-acr-2017/ontology.yaml"]]

    UI -- "REST JSON" --> R
    MIC -- "binary frames" --> WS
    R --> S
    WS --> S
    S --> D
    D --> O
    O --> YAML
    S --> ASR
    S --> SLM --> OL
    S --> DB --> PG
    S --> PD --> PG
```

`make up` runs this as Docker Compose services: **api** (API + built UI + ASR libraries),
**postgres**, **ollama**, and **pgadmin** on demand (`--profile tools`). All ports are published
on `127.0.0.1` only. Imports flow one way, `api → services → domain`, and services reach
adapters only through `AsrEngine`, `SlmClient`, `ReportStore` and `PatientDirectory`
([CONVENTIONS §2](docs/CONVENTIONS.md#2-repository-structure)).

## Application and data flow

`Audio → VAD → ASR → transcript → rule-based extraction (+ SLM in the background, gaps only) →
findings (suggested / confirmed / missing) → ACR TI-RADS scoring → report from template →
completeness checks`

```mermaid
sequenceDiagram
    autonumber
    actor P as Physician
    participant UI as Workspace (browser)
    participant WS as Dictation WebSocket
    participant ASR as Local ASR + VAD
    participant EX as Extraction + scoring
    participant SLM as SLM (Ollama)
    participant DB as PostgreSQL

    P->>UI: speaks (mic on, or F9)
    UI->>WS: 100 ms PCM chunks
    WS->>ASR: decode
    ASR-->>UI: partial text
    ASR->>WS: final utterance (after a pause)
    alt starts with the wake word "Trợ lý ơi"
        WS-->>UI: command (next nodule, preview, finish, …) — never stored
    else content
        WS->>DB: store transcript segment
        WS->>EX: re-read the whole transcript
        EX-->>UI: report: findings, TR levels, reminders
    end
    P->>UI: stops dictation
    UI->>WS: stop (session ends)
    WS->>SLM: one SLM job for this transcript (queued, background)
    SLM-->>EX: answer stored with the case, merged into empty findings (labelled AI)
    P->>UI: confirms / corrects → overrides stored, never replaced by later dictation
    P->>UI: Hoàn tất → A4 preview → In báo cáo
```

- Extraction (`backend/app/domain/tirads/dictation/`) re-reads the whole transcript after each
  utterance, so corrections and edited lines are handled; every suggestion keeps the transcript
  line and the lexicon rule that produced it (shown under each finding).
- Physician choices are stored as overrides and are never replaced by later dictation.
- The SLM (`backend/app/services/slm.py`) runs after dictation pauses, one job at a time; its
  answer is stored with the case for that exact transcript and merged only into empty findings
  (`domain/tirads/dictation/slm_merge.py`), labelled "AI" for the physician to confirm.
- ACR TI-RADS knowledge lives in one ontology, `data/forms/tirads-acr-2017/ontology.yaml`: points, levels,
  FNA / follow-up thresholds, field values and labels, dictation phrases, constraints and
  inference rules. Scoring, the dictation normalizer, the checks, the SLM prompt, the extraction
  schema and the SLM benchmark are all derived from it (`make ontology`, see
  [docs/ontology.md](docs/ontology.md)). A TI-RADS level the physician states is compared, never used.
- Department FNA rules stricter than ACR (TR5 always, TR4 at the isthmus or against the capsule;
  ADR 0005) are on by default; `V2R_DEPARTMENT_RULES=off` gives pure ACR TI-RADS 2017.
- Department dictation conventions (ADR 0007): the isthmus is given in mm only, with no
  default sentence; "phá vỡ vỏ bao" is extra-thyroidal extension (and counts as against the
  capsule for FNA); "nốt tăng âm (lấm tấm) không kèm đuôi sao chổi lớn" is punctate foci and
  "nốt tăng âm kèm đuôi sao chổi lớn" is the comet-tail artifact alone.
- Normal phrases the physician did not dictate ("Hiện không thấy hạch bệnh lý") are shown as
  unconfirmed defaults until confirmed: not mentioned is not normal.
- Templates (`data/forms/tirads-acr-2017/templates/`) define the description blocks and default phrases; physicians
  can save their own variants from the UI.

<details>
<summary><b>How the ontology feeds every component</b></summary>

```mermaid
flowchart LR
    Y[["data/forms/tirads-acr-2017/ontology.yaml"]] -->|make ontology| SC["schemas/*.json<br/>extraction · assessment · rules"]
    Y --> PR["prompts/extraction/v2/system.md"]
    Y --> NZ["dictation lexicon<br/>(phrases → values)"]
    Y --> SCO["scoring · thresholds · constraints"]
    Y --> FD["GET /field-definitions<br/>(labels, options, points)"]
    Y --> BM["eval/slm benchmark"]
    SC --> T["tests: schema ↔ Pydantic"]
```

`make check` fails when a generated file is out of date (`python -m app.forms.tirads.export --check`).
</details>

## Project structure

```text
V2TI-RADS/
├─ backend/
│  ├─ app/
│  │  ├─ api/v1/        # routers: reports, patients, templates, auth, consents, asr, voice-*
│  │  ├─ services/      # reports, dictation (WebSocket), slm, auth, voice profiles, enrollment, seed
│  │  ├─ domain/        # dictation/ (extraction, lexicon, commands, voice), tirads/, report/, findings/
│  │  ├─ adapters/      # asr/ (zipformer, elevenlabs, VAD, biasing), slm/ (ollama), storage/, patients/
│  │  ├─ ontology/      # loads tirads.yaml, exports schemas, rules and the prompt
│  │  ├─ prompts/       # extraction/v2 (template + generated prompt + few-shot cases)
│  │  ├─ messages/      # all physician-facing Vietnamese text
│  │  └─ core/          # config, JSON logging, errors, passwords
│  ├─ migrations/       # Alembic revisions (the only place the schema changes)
│  └─ tests/            # unit/, integration/, model/ (real models, excluded from CI)
├─ ui/                  # React + Vite; src/views, src/workspace, src/audio, src/components
├─ data/                # ontology/, schemas/ (generated), templates/, synthetic/
├─ eval/                # asr/, slm/ benchmarks and results/ (dated summaries)
├─ video/               # source of the intro film (rendered output in ui/public/media)
├─ docs/                # CONVENTIONS, API contract, ontology, ADRs, manual tests, README assets
├─ scripts/             # generate_contributions.py (README analytics)
├─ docker/  docker-compose*.yml  Makefile  pyproject.toml  uv.lock  alembic.ini
```

| Path | Purpose |
| --- | --- |
| `backend/app/` | FastAPI app: API, services, domain (extraction, TI-RADS, report), adapters |
| `ui/` | React + Vite UI, built to `ui/dist` and served by the API — see `docs/adr/0002` |
| `video/` | Source and render script of the landing-page intro film — see `video/README.md` |
| `data/forms/tirads-acr-2017/schemas/` | Extraction/assessment JSON schemas and TI-RADS rules |
| `backend/migrations/` | Alembic migrations of the PostgreSQL schema — see `docs/adr/0006` |
| `data/forms/tirads-acr-2017/templates/` | Built-in TI-RADS report templates |
| `data/templates/` | The printed report header |
| `eval/` | Evaluation scripts and results |
| `docs/` | Conventions, API contract, ADRs; `docs/assets/` and `docs/contribution-data/` hold this README's images and data |
| `scripts/` | Repository scripts; `generate_contributions.py` rebuilds the contribution analytics |

See [docs/CONVENTIONS.md](docs/CONVENTIONS.md) §2 for the structure and team conventions, and
[docs/api.md](docs/api.md) for the API.

## Getting started

### Docker (recommended)

```bash
cp .env.example .env       # set POSTGRES_PASSWORD, ZIPFORMER_HOST_DIR / PHOWHISPER_HOST_DIR (and V2R_PORT if 8000 is taken)
make up                    # docker compose up -d --build: API + UI + local ASR + PostgreSQL + Ollama
```

Open http://localhost:8000 (or your `V2R_PORT`) in Chrome or Edge. The first build downloads
the CUDA libraries (~2 GB); later starts take seconds. Requires Docker Desktop with WSL2 and an
NVIDIA driver on Windows. `make down` stops it; cases persist in the `pgdata` volume.

### Local

```bash
make setup                 # once: uv sync --all-extras, pre-commit hooks, build the UI
cp .env.example .env       # then set V2R_ASR_ZIPFORMER_DIR / V2R_ASR_PHOWHISPER_DIR and the passwords
make db                    # PostgreSQL in Docker (or point V2R_DATABASE_URL at your own server)
make run                   # migrations, then API + UI on http://localhost:8000 (API docs at /docs)
make ui-dev                # optional: hot-reload UI on http://localhost:5173
```

`uv sync` is only needed again when dependencies change. Use `make run` / `make check` (they
pass `--all-extras`): a plain `uv run` or `uv sync` removes the ASR extras from the venv, and the
next `uv sync --extra asr` reinstalls them.

The first start seeds a fictional patient registry and two earlier studies (`V2R_SEED_DEMO`);
`make reset-demo` empties the database and restores them without restarting the app. The app
runs without ASR models (typed transcript) and without the SLM.

## Configuration and usage

> **Renamed from Voice2TI-RADS (2026-12-09).** Settings now use the prefix `V2R_` instead of
> `V2T_`. An old `.env` still works: `V2T_*` names are read when no `V2R_*` twin is set, and the
> API logs a warning until they are renamed. Browser preferences (theme, layout, microphone) move
> over on their own; the session cookie is new, so everyone signs in once more, and the consent
> notice has a new version, so each physician confirms it again.

### Database

Patients, cases, the audit trail and custom templates live in PostgreSQL ([ADR 0006](docs/adr/0006-postgresql-database.md)).
`make up` runs it as the `postgres` service (pinned image, named volume `pgdata`, health check,
published on `127.0.0.1:${POSTGRES_PORT:-5432}` only); the API waits until it is healthy and
applies the Alembic migrations before it starts. In production, point `V2R_DATABASE_URL` at a
managed or dedicated PostgreSQL and run `make migrate` (or the image's start command) against it.

```bash
make pgadmin               # pgAdmin 4 on http://localhost:5050 (development only)
make migrate               # apply pending migrations (Docker does this on start)
make reset-demo            # empty the database and reseed the demo patients
uv run alembic revision --autogenerate -m "add x"   # new migration after editing tables.py
```

pgAdmin logs in with `PGADMIN_EMAIL` / `PGADMIN_PASSWORD` from `.env`; the database is already
registered under *Voice2RADS* and asks for `POSTGRES_PASSWORD` the first time (tick *Save
password*). It is never started by `make up`. Passwords in `.env` must be URL-safe (letters,
digits, `-`, `_`, `.`) because the API builds its database URL from them.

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

Set `V2R_SLM_BACKEND=ollama` and `V2R_SLM_MODEL` in `.env` (`off` disables it). The app sends
exactly the request the SLM benchmark measures (same prompt, few-shot cases, schema and
options; the version is logged at start-up), so switching to the model the benchmark picks is
a one-line change. The SLM shares the GPU with PhoWhisper: on a 4 GB card prefer a model of
≤ 2 GB or the Nhanh (CPU) ASR mode.

### ASR models (optional)

The app runs without models (typed transcript, demo patients); the microphone is enabled once an
engine is ready. Point `.env` at the local models produced by `eval/asr/`:

| Mode | Setting | Folder |
| --- | --- | --- |
| Nhanh (Zipformer, CPU) | `V2R_ASR_ZIPFORMER_DIR` | `g-group-ai-lab/gipformer1.5-68M-rnnt` (MIT) at a pinned revision: `eval/asr/download.py --only gipformer1.5-68m` (encoder/decoder/joiner `.onnx`, `tokens.txt`, `bpe.model`; ADR 0010) |
| Tối ưu (ElevenLabs API) | `V2R_ASR_CLOUD_API_KEY` | no local model: the pass is sent once at stop to `scribe_v2_medical`; **the audio leaves the machine**, and the SLM alone fills the draft (`V2R_SLM_SOLE_SOURCE`; ADR 0011) |

Zipformer is loaded at start-up and stays in memory while Tối ưu is active: it decodes a pass the
API could not, so switching between the two modes is instant. `V2R_ASR_MODES=fast` keeps all audio
on the machine. PhoWhisper is no longer an app mode (2026-12-09); it remains in the ASR benchmark.

### Demo patients and workflow

**Tạo ca mới** asks for the patient's PID; name, gender and date of birth come from the patient
directory ([ADR 0008](docs/adr/0008-patient-directory-by-pid.md)). Until the hospital system is
connected, the directory is this database, seeded with 20 fictional patients:

| PID | Patient (fictional) | Note |
| --- | --- | --- |
| 24010501 | Nguyễn Thị Lan | Earlier printed study (Lịch sử khám), 6 months ago |
| 24010503 | Lê Thị Hoa | Earlier printed study, 1 year ago |
| 24010502, 24010504 – 24010520 | Trần Văn Minh, Phạm Quốc Bảo, … | No earlier study |

An unknown PID can be registered from the dialog while `V2R_PATIENT_REGISTRATION=true` (set it
to `false` in production).

Workflow: **Tạo ca mới** → type the PID → **Tạo và mở** → choose Nhanh or Tối ưu → turn on the microphone (or F9) → dictate → watch the transcript and
report → click a choice to confirm or correct a finding → check the reminders → **Hoàn tất** →
A4 preview → **In báo cáo** (status becomes **Đã in**).

Dictation scripts with their expected results, one per template, are in
[docs/manual-tests/three-templates.md](docs/manual-tests/three-templates.md).

<details>
<summary><b>Configuration reference</b> (most-used <code>V2R_</code> variables; the full list with comments is <code>.env.example</code>)</summary>

| Variable | Default | Purpose |
| --- | --- | --- |
| `V2R_DATABASE_URL` | built from `POSTGRES_*` in Docker | PostgreSQL URL (`postgresql+psycopg://…`) |
| `V2R_SEED_DEMO` | `true` | Seed fictional patients and earlier studies on first start |
| `V2R_PATIENT_REGISTRATION` | `true` | Allow registering an unknown PID (set `false` in production) |
| `V2R_ASR_ZIPFORMER_DIR`, `V2R_ASR_PHOWHISPER_DIR` | empty | Local ASR model folders (Nhanh / Tối ưu) |
| `V2R_ASR_DEFAULT_ENGINE` | `fast` | Engine active at start-up |
| `V2R_ASR_KEEP_LOADED` | `true` | Keep both engines in memory |
| `V2R_ASR_MODES` | `fast,accurate` | Dictation modes offered (`fast` alone without a GPU) |
| `V2R_SLM_BACKEND`, `V2R_SLM_MODEL` | `off`, `qwen3.5:4b` | SLM: `ollama` (local) or `openai` (OpenAI-compatible API, needs `V2R_SLM_API_KEY`) |
| `V2R_DEMO_MODE`, `V2R_CONSENT_NOTICE` | `false`, `hospital` | Online demo: banner, neutral header, `cloud_demo` consent notice |
| `V2R_DEPARTMENT_RULES` | `true` | Department FNA rules (`off` = pure ACR TI-RADS 2017) |
| `V2R_VOICE_COMMANDS`, `V2R_VOICE_WAKE_WORD` | `true`, empty (= "trợ lý ơi") | Voice command routing and wake word |
| `V2R_AUTH_REQUIRED`, `V2R_SIGNUP_CODE` | `true`, empty | Sign-in; department code for new accounts (empty: sign-up open only when `V2R_ENV=dev`) |
</details>

## Development and deployment

While editing code, use `make dev` instead of `make up`. It runs the same image with `backend/`,
`data/` and `ui/dist` mounted from the checkout: Python and data edits restart the server
within seconds (the ASR models reload too), UI edits show after `make ui-build` and a browser
refresh. Rebuild only when dependencies change. `make up` switches back to the baked image.

Read [docs/CONVENTIONS.md](docs/CONVENTIONS.md) before opening a PR. `make check` runs ruff,
mypy and the tests; `uv run pytest -m model` runs the real-model test (set `V2R_TEST_AUDIO`).
Unit tests use in-memory SQLite built by the same migrations; set `V2R_TEST_DATABASE_URL` (for
example to the `make db` database) to also run the storage tests on PostgreSQL, as CI does. They
work in a throwaway schema and leave the data alone.

| Task | Command |
| --- | --- |
| Lint, types, tests (as CI) | `make check` |
| Regenerate schemas, rules and prompt from the ontology | `make ontology` |
| SLM benchmark | `make bench-check`, `make bench MODELS="qwen3.5:4b"`, `make bench-score` |
| Re-render the intro film | `make video` (see [video/README.md](video/README.md)) |
| Rebuild the README contribution analytics | `python scripts/generate_contributions.py` (see [Methodology](#methodology-and-limitations)) |

**Git workflow.** GitHub Flow with an integration branch: short-lived `<type>/<description>`
branches → pull request into `develop` (one approval, CI green, merge commit) → release PR into
`main`. CI (`.github/workflows/ci.yml`) runs `ruff format --check`, `ruff check`, `mypy` and
`pytest -m "not model"` with a PostgreSQL service on every PR.

**Deployment.** The app is designed for a workstation next to the ultrasound machine: `make up` (Docker Compose) or the
API image with `V2R_DATABASE_URL` pointing at a managed PostgreSQL and `make migrate` run against
it. Before production: set `V2R_PATIENT_REGISTRATION=false`, a `V2R_SIGNUP_CODE`, real header
data in `data/templates/report_header.json`, and `V2R_AUTH_COOKIE_SECURE=true` behind HTTPS.
The online demo for testers (Cloud Run + Neon, CPU only) is in [deploy/cloudrun](deploy/cloudrun/README.md);
it is not a hospital deployment.

<details>
<summary><b>Troubleshooting</b></summary>

- **Port 8000 is taken**: set `V2R_PORT` in `.env` (Docker publishes the API there).
- **ASR libraries disappeared from the venv**: a plain `uv run` / `uv sync` removed the extras;
  use `make run` / `make check`, or `uv sync --all-extras`.
- **Ollama port 11434 in use**: quit the host Ollama app (Docker's `ollama` service publishes the
  port) or reuse the host's models with `OLLAMA_MODELS_DIR`.
- **SLM is slow or times out**: on a 4 GB GPU Ollama runs part of `qwen3.5:4b` on the CPU while
  PhoWhisper holds VRAM; prefer a ≤ 2 GB model or the Nhanh engine, or raise `V2R_SLM_TIMEOUT_S`.
- **Microphone stays disabled**: no ASR engine is loaded; check the model folders in `.env` and
  `GET /api/v1/asr/engines`.
- **Database password errors**: passwords in `.env` must be URL-safe (letters, digits, `-`, `_`, `.`).
- **App refuses to start on an outdated schema**: run `make migrate`.
</details>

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
- No roles, HIS/RIS/PACS integration or multi-user locking (out of MVP scope).

---

## Team

| Member | GitHub | Main areas (from the analysis below) |
| --- | --- | --- |
| **Lê Hoàng Thiên Phú** | [@thienphu7](https://github.com/thienphu7) | Architecture and MVP, ontology and scoring, ASR and SLM pipeline, PostgreSQL, accounts and consent, voice commands, benchmarks, intro film |
| **Bùi Tiến Cường** | [@cuongwork](https://github.com/cuongwork) | Extraction and report correctness, voice profiles and enrollment, audio and logging fixes, SLM benchmark results |
| **Nguyễn Hải Hoàng** | [@hoang9605](https://github.com/hoang9605), [@hoang9605-2](https://github.com/hoang9605-2) (one person, two accounts) | Workspace redesign, case list and history, landing page, physician-confirmed TR level, code review |

## Team contribution and development analytics

Who contributed what, how, when, and with what effect on the product. All numbers come from the
`develop` history up to the analysis cutoff (commit `1690044`, 24 Nov 2026, before this README
redesign) and from the repository's pull requests, and are regenerated by
[`scripts/generate_contributions.py`](scripts/generate_contributions.py). Read the
[methodology and limitations](#methodology-and-limitations) before comparing people: commit and
line counts are not measures of effort or quality.

### Contribution overview

<img src="docs/assets/contributions/overview-cards.svg" alt="Contribution overview cards: per member commits and share, lines added and deleted, files touched, active days, PRs landed, reviews given, commits touching tests" width="100%">

<img src="docs/assets/contributions/share-by-metric.svg" alt="Share of the team total for six metrics: commits, substantive lines, files touched, active days, PRs landed, reviews given" width="100%">

<details>
<summary><b>All numbers as a table</b></summary>

<!-- contrib:overview:start -->
| Metric | Lê Hoàng Thiên Phú | Bùi Tiến Cường | Nguyễn Hải Hoàng |
| --- | ---: | ---: | ---: |
| Non-merge commits (share) | 75 (62.5%) | 33 (27.5%) | 12 (10.0%) |
| Substantive lines added / deleted | +29,909 / −2,854 | +5,993 / −328 | +2,199 / −471 |
| Share of substantive lines changed | 78.5% | 15.1% | 6.4% |
| Median lines per commit | 139 | 83 | 79 |
| Unique files touched | 318 | 77 | 36 |
| Active days (of 23) | 11 | 9 | 3 |
| PRs opened / landed in develop | 48 / 46 | 23 / 19 | 7 / 7 |
| PRs still open / closed unmerged | 0 / 1 | 3 / 0 | 0 / 0 |
| Reviews given on others' PRs | 17 | 14 | 40 |
| Landed PRs they merged | 39 | 9 | 24 |
| Commits that also touch tests | 31 | 25 | 2 |

Team: **120** non-merge commits, **92** merge commits, **72** of 78 pull requests landed in `develop`, **41,754** substantive lines changed (7,591 more in excluded files), **340** files. 1 bot commit is listed separately.
<!-- contrib:overview:end -->

</details>

### Feature ownership matrix

Roles are computed with one rule for everyone from the feature's files: a member's weight is the
mean of their share of the feature's substantive lines and of its commits. 🟢 **Primary** has the
largest weight (≥ 60 %, or the largest when nobody reaches it and nobody else has ≥ 30 %);
🔵 **Shared** is used for every member with ≥ 30 % when nobody has 60 %; 🟡 Supporting has ≥ 15 %
or ≥ 3 commits; ⚪ Minor is anything less; — means no commit touched the feature;
❔ is shown when the feature has fewer than two commits. The last column gives the basis
(commits *c* / substantive lines *l*).

<!-- contrib:ownership:start -->
| Feature | Lê Hoàng Thiên Phú | Bùi Tiến Cường | Nguyễn Hải Hoàng | Basis |
| --- | :---: | :---: | :---: | --- |
| Voice commands (wake word) | 🟢 **Primary** | 🟡 Supporting | — | Phú 4c/449l · Cường 1c/70l |
| Voice profiles & enrollment reading | 🟡 Supporting | 🟢 **Primary** | — | Phú 5c/426l · Cường 4c/2,000l |
| Accounts & voice-data consent | 🟢 **Primary** | — | — | Phú 4c/1,958l |
| SLM (local LLM) extraction | 🟢 **Primary** | 🟡 Supporting | — | Phú 19c/2,765l · Cường 8c/507l |
| Speech recognition & audio pipeline | 🟢 **Primary** | 🟡 Supporting | 🟡 Supporting | Phú 23c/5,042l · Cường 8c/754l · Hoàng 3c/65l |
| Rule-based dictation extraction | 🟢 **Primary** | 🟡 Supporting | — | Phú 20c/2,852l · Cường 11c/1,009l |
| ACR TI-RADS ontology, scoring & department rules | 🟢 **Primary** | ⚪ Minor | ⚪ Minor | Phú 18c/3,421l · Cường 1c/10l · Hoàng 1c/110l |
| PostgreSQL persistence & migrations | 🟢 **Primary** | ⚪ Minor | — | Phú 5c/1,671l · Cường 1c/131l |
| Patients by PID, case list & study history | 🟢 **Primary** | ⚪ Minor | 🟡 Supporting | Phú 7c/1,094l · Cường 2c/18l · Hoàng 2c/299l |
| Report templates, completion & A4 print | 🟢 **Primary** | 🟡 Supporting | 🟡 Supporting | Phú 23c/4,435l · Cường 8c/1,202l · Hoàng 5c/295l |
| Reporting workspace UI | 🟢 **Primary** | 🟡 Supporting | 🟡 Supporting | Phú 22c/2,598l · Cường 6c/121l · Hoàng 8c/1,574l |
| Landing page | 🟢 **Primary** | ⚪ Minor | 🟡 Supporting | Phú 9c/383l · Cường 1c/1l · Hoàng 2c/315l |
| Intro film (narrated, rendered) | 🟢 **Primary** | — | — | Phú 5c/2,215l |
| Platform, CI, Docker & conventions | 🟢 **Primary** | 🟡 Supporting | 🟡 Supporting | Phú 44c/3,454l · Cường 10c/498l · Hoàng 3c/12l |
<!-- contrib:ownership:end -->

> [!IMPORTANT]
> The matrix measures who changed a feature's files, not who designed it. Two cases where the
> numbers understate a member: **Hoàng** built the first landing page (#19) and redesigned the
> workspace with the TR scale and in-place editing (#20), both later extended by Phú; **Cường** wrote most of the fixes that keep
> physician edits and finalized reports intact (#28, #29, #72), which sit in large files first
> written by Phú.

### Feature-to-contributor traceability

Each showcased feature, the pull requests that delivered it and what they changed.
PR links point to [github.com/thienphu7/V2TI-RADS](https://github.com/thienphu7/V2TI-RADS/pulls?q=is%3Apr).

| Feature (screen) | Primary · supporting | Modules | Representative pull requests | Delivered functionality |
| --- | --- | --- | --- | --- |
| Dictation and ASR ([workspace](docs/assets/screenshots/04-workspace-dictation.png), [audio settings](docs/assets/screenshots/09-audio-settings-voice-profile.png)) | Phú · Cường, Hoàng | `adapters/asr`, `services/dictation.py`, `ui/src/audio` | [#15](https://github.com/thienphu7/V2TI-RADS/pull/15), [#52](https://github.com/thienphu7/V2TI-RADS/pull/52) (Phú); [#38](https://github.com/thienphu7/V2TI-RADS/pull/38), [#59](https://github.com/thienphu7/V2TI-RADS/pull/59) (Cường); [#61](https://github.com/thienphu7/V2TI-RADS/pull/61) (Hoàng) | Silero VAD, vocabulary biasing, gipformer1.5 fast engine; microphone settings and a resampler that no longer drops samples; app-styled microphone picker |
| Rule-based extraction ([workspace](docs/assets/screenshots/04-workspace-dictation.png)) | Phú · Cường | `domain/tirads/dictation`, `domain/common` | [#5](https://github.com/thienphu7/V2TI-RADS/pull/5), [#32](https://github.com/thienphu7/V2TI-RADS/pull/32), [#39](https://github.com/thienphu7/V2TI-RADS/pull/39) (Phú); [#40](https://github.com/thienphu7/V2TI-RADS/pull/40), [#64](https://github.com/thienphu7/V2TI-RADS/pull/64), [#65](https://github.com/thienphu7/V2TI-RADS/pull/65), [#73](https://github.com/thienphu7/V2TI-RADS/pull/73) (Cường) | Extraction with evidence, department conventions; repeated and partial re-reads folded into the right nodule, ASR spellings of TI-RADS and sizes, two nodules in one utterance |
| SLM fill-in | Phú · Cường | `adapters/slm`, `services/slm.py`, `slm_merge.py`, `eval/slm` | [#6](https://github.com/thienphu7/V2TI-RADS/pull/6), [#8](https://github.com/thienphu7/V2TI-RADS/pull/8), [#69](https://github.com/thienphu7/V2TI-RADS/pull/69), [#70](https://github.com/thienphu7/V2TI-RADS/pull/70) (Phú); [#13](https://github.com/thienphu7/V2TI-RADS/pull/13), [#60](https://github.com/thienphu7/V2TI-RADS/pull/60), [#74](https://github.com/thienphu7/V2TI-RADS/pull/74) (Cường) | Ontology-driven benchmark and Ollama client, SLM-first merge; benchmark results, SLM answers kept out of logs, only real SLM nodules added |
| TI-RADS scoring and rules ([TR scale](docs/assets/screenshots/04-workspace-dictation.png)) | Phú · Hoàng | `domain/tirads`, `forms/tirads`, `data/forms/tirads-acr-2017/ontology.yaml` | [#5](https://github.com/thienphu7/V2TI-RADS/pull/5), [#11](https://github.com/thienphu7/V2TI-RADS/pull/11) (Phú); [#16](https://github.com/thienphu7/V2TI-RADS/pull/16) (Hoàng) | Ontology, points and thresholds, department FNA rules; the TR level the physician confirms is reported with a warning |
| Reporting workspace ([workspace](docs/assets/screenshots/04-workspace-dictation.png), [dark](docs/assets/screenshots/08-workspace-dark-finalized.png)) | Phú · Hoàng, Cường | `ui/src/views/Workspace.jsx`, `ui/src/workspace` | [#5](https://github.com/thienphu7/V2TI-RADS/pull/5), [#23](https://github.com/thienphu7/V2TI-RADS/pull/23), [#75](https://github.com/thienphu7/V2TI-RADS/pull/75) (Phú); [#20](https://github.com/thienphu7/V2TI-RADS/pull/20), [#62](https://github.com/thienphu7/V2TI-RADS/pull/62) (Hoàng); [#63](https://github.com/thienphu7/V2TI-RADS/pull/63) (Cường) | React workspace, severity colours, dictated volumes; **TR scale and in-place report editing**, delete-nodule warning with undo; nodule voice navigation |
| Cases by PID and history ([new case](docs/assets/screenshots/03-new-case-by-pid.png), [list](docs/assets/screenshots/02-case-list.png), [history](docs/assets/screenshots/05-patient-history.png)) | Phú · Hoàng | `adapters/patients`, `views/CaseList.jsx`, `components/NewCaseDialog.jsx` | [#36](https://github.com/thienphu7/V2TI-RADS/pull/36) (Phú); [#17](https://github.com/thienphu7/V2TI-RADS/pull/17), [#18](https://github.com/thienphu7/V2TI-RADS/pull/18) (Hoàng) | Patient directory by PID; PID-first case list, history items per case, history detail window |
| Completion and print ([preview](docs/assets/screenshots/06-a4-preview.jpg), [print](docs/assets/screenshots/07-print-output.jpg)) | Phú · Cường, Hoàng | `domain/tirads/render.py`, `services/reports/`, `views/Preview.jsx`, `data/forms/tirads-acr-2017/templates` | [#5](https://github.com/thienphu7/V2TI-RADS/pull/5), [#24](https://github.com/thienphu7/V2TI-RADS/pull/24) (Phú); [#28](https://github.com/thienphu7/V2TI-RADS/pull/28), [#29](https://github.com/thienphu7/V2TI-RADS/pull/29), [#72](https://github.com/thienphu7/V2TI-RADS/pull/72) (Cường); [#20](https://github.com/thienphu7/V2TI-RADS/pull/20) (Hoàng) | Report rendering, finalization and print record, auto-switch to the nodule template; edits stay on their nodule, finalized reports keep their template and extraction |
| Voice commands | Phú · Cường | `domain/common/commands.py`, dictation WebSocket | [#44](https://github.com/thienphu7/V2TI-RADS/pull/44), [#53](https://github.com/thienphu7/V2TI-RADS/pull/53), [#58](https://github.com/thienphu7/V2TI-RADS/pull/58) (Phú); [#55](https://github.com/thienphu7/V2TI-RADS/pull/55), [#63](https://github.com/thienphu7/V2TI-RADS/pull/63) (Cường) | Router, WebSocket routing, UI actions, wake word; dictated text kept out of the command log |
| Voice profiles ([audio settings](docs/assets/screenshots/09-audio-settings-voice-profile.png)) | Cường · Phú | `domain/tirads/dictation/voice.py`, `enrollment.py`, `api/v1/voice_*` | [#41](https://github.com/thienphu7/V2TI-RADS/pull/41), [#42](https://github.com/thienphu7/V2TI-RADS/pull/42), [#54](https://github.com/thienphu7/V2TI-RADS/pull/54) (Cường); [#49](https://github.com/thienphu7/V2TI-RADS/pull/49), [#51](https://github.com/thienphu7/V2TI-RADS/pull/51) (Phú) | Per-physician variants, enrollment reading API and UI; profiles tied to the account and its consent |
| Accounts and consent ([consent](docs/assets/screenshots/10-voice-consent.jpg), [sign-in](docs/assets/screenshots/11-sign-in.jpg)) | Phú | `services/auth.py`, `api/v1/auth.py`, `consents.py`, `views/Auth.jsx` | [#49](https://github.com/thienphu7/V2TI-RADS/pull/49), [#67](https://github.com/thienphu7/V2TI-RADS/pull/67) | Staff accounts, sessions, recorded consent per purpose (ADR 0009) |
| PostgreSQL | Phú | `adapters/storage`, `backend/migrations` | [#30](https://github.com/thienphu7/V2TI-RADS/pull/30) | PostgreSQL + Alembic + pgAdmin, SQLite for unit tests |
| Landing page and film ([landing](docs/assets/screenshots/01-landing.jpg), [video](#video-demo)) | Phú · Hoàng | `views/Landing.jsx`, `video/` | [#19](https://github.com/thienphu7/V2TI-RADS/pull/19) (Hoàng); [#27](https://github.com/thienphu7/V2TI-RADS/pull/27), [#34](https://github.com/thienphu7/V2TI-RADS/pull/34) (Phú) | First landing page; narrated intro film and its render pipeline, calmer sections |
| Evaluation | Phú · Cường | `eval/`, `eval/results` | [#4](https://github.com/thienphu7/V2TI-RADS/pull/4), [#47](https://github.com/thienphu7/V2TI-RADS/pull/47), [#66](https://github.com/thienphu7/V2TI-RADS/pull/66) (Phú); [#13](https://github.com/thienphu7/V2TI-RADS/pull/13), [#73](https://github.com/thienphu7/V2TI-RADS/pull/73) (Cường) | ASR benchmarks (two rounds), oracle-repair study; SLM results, gipformer bug-or-gap check |

### Where each member worked

<img src="docs/assets/contributions/layer-matrix.svg" alt="Heatmap of commits and substantive lines per member across ten architectural layers" width="100%">

<details>
<summary><b>Same view by product feature</b></summary>

<img src="docs/assets/contributions/feature-matrix.svg" alt="Heatmap of commits and substantive lines per member across fourteen product features" width="100%">
</details>

### Development timeline

```mermaid
timeline
    title Milestones on develop (merge dates)
    02–05 Nov : Conventions and scaffold : ASR benchmark : MVP with ACR TI-RADS ontology, extraction, scoring, React workspace : SLM benchmark
    07–09 Nov : SLM fill-in via Ollama : Department FNA rules : Silero VAD and biasing : Workspace redesign, PID-first case list, landing page
    10–12 Nov : Intro film : PostgreSQL and Alembic : Department dictation conventions : New case by PID : Microphone settings
    16–17 Nov : Voice commands : Voice profiles and enrollment : Accounts and consent : gipformer1.5 fast engine
    19–20 Nov : SLM-first extraction : ASR spelling and nodule fixes : Finalized reports keep their extraction
    24 Nov : Dictated volumes and nodule delete
```

<img src="docs/assets/contributions/activity-heatmap.svg" alt="Heatmap of commits per member per day from 2 to 24 November 2026 with milestones" width="100%">

<details>
<summary><b>Cumulative commits</b></summary>

<img src="docs/assets/contributions/cumulative-commits.svg" alt="Line chart of cumulative commits per member over the project" width="100%">
</details>

| Phase (author dates) | Phú | Cường | Hoàng | What happened |
| --- | ---: | ---: | ---: | --- |
| Foundation · 2–6 Nov | 19 | 0 | 0 | Conventions, scaffold, ASR benchmark, MVP (ontology, extraction, scoring, React UI) |
| Integration · 7–13 Nov | 35 | 8 | 7 | SLM, department rules, workspace and case-list redesign, PostgreSQL, PID, film |
| Voice and hardening · 14–21 Nov | 20 | 25 | 5 | Voice commands, profiles, accounts; extraction, report and audio fixes |
| Polish · 22–24 Nov | 1 | 0 | 0 | Dictated volumes, side-named lymph fields, nodule delete |

### Contribution by work category

<img src="docs/assets/contributions/work-categories.svg" alt="Grouped bars of commits per work category per member" width="100%">

### Collaboration and code review

<img src="docs/assets/contributions/review-network.svg" alt="Review network: approvals given between members, PRs opened and PRs merged per member" width="100%">

- **Every one of the 67 pull requests merged into `develop` was approved by another member**
  (GitHub reviews); 5 more were stacked PRs merged into feature branches.
- **Hoàng reviewed most**: 40 of the 71 reviews given on someone else's PR (31 on Phú's,
  9 on Cường's) and pressed merge on 24 landed PRs.
- **Phú and Cường reviewed each other** (14 and 10 approvals); Phú reviewed all 7 of Hoàng's PRs.
- **Shared features** (from the ownership matrix): reports and completion, the workspace and the
  ASR / audio path have commits from all three members; extraction, SLM and voice commands from
  Phú and Cường.
- Commits to the same file are not counted as collaboration; only reviews, merges and shared
  feature work are.

### Individual contribution profiles

Every profile uses the same layout and the same day scale.

#### Lê Hoàng Thiên Phú · [@thienphu7](https://github.com/thienphu7)

<img src="docs/assets/contributions/profile-phu.svg" alt="Contribution profile of Lê Hoàng Thiên Phú" width="100%">

- **Domains:** all ten layers; his commits most often touch documentation, tests, Web UI and API.
- **Key deliverables:** project conventions and scaffold; the MVP (ACR TI-RADS ontology with
  generated schemas and prompt, dictation extraction, scoring, checks, report API, React
  workspace; PR #5); ASR benchmark and the VAD / biasing / gipformer pipeline; SLM benchmark,
  Ollama client and SLM-first merge; PostgreSQL migration; accounts and consent; voice commands;
  the intro film; dictated volumes.
- **Context:** his three largest commits (MVP backend `4ef289f`, React workspace `cdb37d3`,
  accounts and consent `66be31c`) hold 37 % of his substantive lines; his median commit is 139 lines.

<details>
<summary>Representative commits</summary>

`f4e637e` ontology and generated artifacts · `4ef289f` extraction, scoring, checks and report API ·
`cdb37d3` React workspace · `f1f03b0` Silero VAD, biasing, ASR-slip rules · `889f3de` SLM via Ollama ·
`e370b0b` PostgreSQL with Alembic · `66be31c` sign-in and voice-data consent · `f5b91d5` voice command
router · `fbd2ef1` intro film · `4f7d1c2` dictated volumes and nodule delete
</details>

#### Bùi Tiến Cường · [@cuongwork](https://github.com/cuongwork)

<img src="docs/assets/contributions/profile-cuong.svg" alt="Contribution profile of Bùi Tiến Cường" width="100%">

- **Domains:** tests (25 of 33 commits touch them), domain logic, API and services, Web UI.
- **Key deliverables:** voice profiles (per-physician variants, the enrollment reading API and
  its UI: the primary contributor of that feature); correctness fixes that keep physician edits
  on their nodule and freeze finalized reports; extraction fixes for repeated sentences,
  TI-RADS and size spellings, split nodules and SLM nodules; the microphone resampler; JSON log
  timestamps and SLM data kept out of logs; SLM benchmark results.
- **Context:** most active in the second half (25 of his 33 commits on 14–21 Nov); 3 further PRs
  were open at the cutoff and are not counted.

<details>
<summary>Representative commits</summary>

`181c301` enrollment reading API · `958cc7f` enrollment reading UI · `c9201b3` voice profile variants ·
`7c0ae73` edits stay on their nodule · `97a0f56` finalized report templates · `ee17ec0` finalized
extraction · `cc08f03` ASR spellings of TI-RADS and sizes · `6571d06` two nodules in one utterance ·
`aeaa9d8` resampler · `a08320d` SLM values out of logs
</details>

#### Nguyễn Hải Hoàng · [@hoang9605](https://github.com/hoang9605) / [@hoang9605-2](https://github.com/hoang9605-2)

<img src="docs/assets/contributions/profile-hoang.svg" alt="Contribution profile of Nguyễn Hải Hoàng" width="100%">

- **Domains:** Web UI (10 of 12 commits), with backend changes for the TR level and history.
- **Key deliverables:** the redesigned case workspace with the TR1–TR5 scale and in-place report
  editing (1,277 lines, the sixth-largest commit in the history); the PID-first case
  list, shared UI pieces and the history detail window; the first landing page; reporting the
  TI-RADS level the physician confirms; history items per case; the delete-nodule warning with
  undo and the microphone dropdown.
- **Review and integration:** 40 reviews and 24 merges, the most of the team.
- **Context:** commits on 3 days (7, 9 and 17 Nov); his PRs were opened from `@hoang9605-2` and
  his commits authored as `hoang9605`.

<details>
<summary>Representative commits</summary>

`c160a0b` redesigned workspace with TI-RADS scale and in-place editing · `c95de7f` PID-first case list
and history window · `67b15df` landing page · `26c5b14` physician-confirmed TI-RADS level ·
`ecfb5f2` history items per case · `ba13772` / `17c3d6a` delete-nodule warning and undo ·
`15c945c` microphone picker
</details>

### Key insights for mentor evaluation

1. **Distribution of responsibility.** Phú built the foundation alone in the first phase (all 19
   commits of 2–6 Nov) and touched every layer (10 of 10); Cường worked across 8 layers with an
   emphasis on correctness; Hoàng concentrated on the Web UI (6 layers) and on review.
2. **Different metrics, different pictures.** Phú has 62.5 % of commits and 78.5 % of
   substantive lines; Cường 27.5 % and 15.1 %; Hoàng 10 % and 6.4 % — but **56 % of all reviews**
   are Hoàng's, and Cường's commits touch tests most often (76 %, against 41 % for Phú and 17 %
   for Hoàng).
3. **Phases.** Foundation was Phú's; the integration week involved all three (workspace redesign,
   case list and landing page by Hoàng); in the voice-and-hardening week Cường made the most
   commits (25), mostly fixes with tests in extraction, reports and audio.
4. **Cross-layer work.** Phú: ontology → domain → API → UI → infrastructure → film. Cường: domain
   and API fixes with their tests, plus the enrollment UI. Hoàng: UI with the backend changes it
   needed (physician-confirmed level, history items).
5. **Collaboration.** All 67 PRs into `develop` were approved by someone else; the heaviest pair
   is Hoàng reviewing Phú (31 approvals).
6. **What commit counts miss.** Reviews and merges (Hoàng); fixes that are small in lines but
   protect signed reports and physician edits (Cường); the MVP arriving as a few large commits
   (Phú); and work outside Git — agreeing the department conventions with physicians (ADR 0005,
   0007), the product brief, choosing models, meetings. None of these are scored here.

## Methodology and limitations

<details open>
<summary><b>Scope, sources and identities</b></summary>

- **Cutoff:** `develop` at `1690044197b31c0d03af575370dbe2e2440e759d` (24 Nov 2026), the last
  commit before this README redesign. The documentation commit that adds this analysis is not
  counted. Period: 2 – 24 Nov 2026 (author dates, UTC+7).
- **Sources:** `git log` with `--numstat -M` (rename-aware) on the cutoff, and the GitHub pull
  request list with reviews (`gh pr list`, cached in
  [`docs/contribution-data/pull_requests.json`](docs/contribution-data/pull_requests.json)).
- **Identities:** Git author names are mapped to members (`thienphu7`, `Hoang Thien Phu Le` → Phú;
  `Bui Tien Cuong`, `cuongwork` → Cường; `hoang9605`, `hoang9605-2` → Hoàng). Each name was
  checked against its author e-mail; no name is shared between people, and the similar
  `Hoang Thien Phu Le` belongs to Phú by e-mail. An unknown author stops the script.
- **Merges:** the 92 merge commits (GitHub merge button and branch syncs) are excluded from code
  metrics; PR merges are counted from the PR data instead. Commits of stacked PRs reach
  `develop` once, so they are counted once.
- **Bot:** 1 commit by `copilot-swe-agent[bot]` (a lint fix) is excluded.
- **Co-authors:** 95 commits carry `Co-authored-by` trailers that name AI coding assistants;
  none names a team member, so each commit is attributed wholly to its Git author.
</details>

<details>
<summary><b>Metric definitions and exclusions</b></summary>

| Metric | Definition |
| --- | --- |
| Commits | Non-merge commits by the member's author names |
| Substantive lines | Added + deleted lines, excluding lock files (`uv.lock`, `package-lock.json`), generated files (`data/ontology/generated/`, `data/schemas/*.json`, the generated prompt `system.md`), binaries (fonts, images, audio, video) and the rendered film |
| Files touched | Distinct paths changed (rename destination), excluded files included |
| Active days | Distinct author dates (UTC+7) with at least one commit |
| PRs landed | PRs whose merge commit is in the cutoff; open, closed and stacked PRs are listed separately |
| Reviews given | GitHub reviews on a PR authored by someone else |
| Layer / feature | Each path belongs to one layer and one feature (first matching pattern in the script); a commit counts once for every layer or feature it touches |
| Work category | One per commit: `eval` scope or eval-only files → Research; `test` type or test-only files → Testing; `docs` → Documentation; `refactor` → Refactoring; `style` → UI/UX; `fix`/`feat` on UI-only files with a presentation word (redesign, polish, align, colour, drop the, …) → UI/UX (*heuristic*, marked in the CSV); other `fix` → Bug fixing; other `feat` → Feature; the rest → Infrastructure & maintenance |

Excluded lines (7,591) are reported in [`summary.json`](docs/contribution-data/summary.json); each
commit's category and the rule that chose it are in [`commits.csv`](docs/contribution-data/commits.csv).
</details>

<details>
<summary><b>Known limitations</b></summary>

- Lines and commits do not measure effort, difficulty or quality; one large import and one
  careful one-line fix count very differently.
- Categories come from the Conventional Commit type plus file paths; a `fix` that adds
  behaviour is still a bug fix, and the UI/UX rule is a heuristic.
- Feature and layer patterns are path-based; shared files (for example `services/reports.py`)
  credit whoever edits them, not who designed the logic.
- Reviews are GitHub approvals; discussion in meetings or chat is not visible.
- Work on branches not merged by the cutoff (3 open PRs by Cường) is not counted.
- Formatting-only changes are not separated beyond the `style` type.
</details>

<details>
<summary><b>Regenerate the analytics</b></summary>

```bash
python scripts/generate_contributions.py                # same cutoff, cached PR data: same numbers
python scripts/generate_contributions.py --refresh-prs  # re-download PRs and reviews with gh
python scripts/generate_contributions.py --rev develop  # analyse a newer develop
```

The script uses the standard library only. It writes `docs/contribution-data/` (CSV, JSON),
the SVG charts in `docs/assets/contributions/` and the two tables between the
`<!-- contrib:… -->` markers in this README. The phase table, the insights and the
traceability table are written by hand from these outputs and must be checked after a rerun.
</details>

## Further documentation

| Document | Content |
| --- | --- |
| [docs/CONVENTIONS.md](docs/CONVENTIONS.md) | Engineering standards: structure, Git workflow, Python, API, AI components, testing |
| [docs/api.md](docs/api.md) | API contract: endpoints, data model, voice profiles, dictation WebSocket |
| [docs/ontology.md](docs/ontology.md) | The ACR TI-RADS ontology and what is generated from it |
| [docs/adr/](docs/adr/) | Architecture decisions 0001–0011 (React UI, physician-reviewed form, ontology, department FNA rules, PostgreSQL, dictation conventions, PID directory, accounts and consent, fast ASR engine, cloud ASR with the SLM as sole source) |
| [docs/manual-tests/three-templates.md](docs/manual-tests/three-templates.md) | Dictation scripts and expected results for the three templates |
| [eval/results/](eval/results/) | Dated benchmark summaries: ASR (two rounds), VAD, biasing, SLM, merge policy, full-stack oracle |
| [video/README.md](video/README.md) | How the intro film is written, narrated and rendered |
