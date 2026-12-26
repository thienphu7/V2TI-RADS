<p align="center">
  <img src="docs/assets/branding/banner.svg" alt="Voice2RADS: Vietnamese dictation to a structured ACR TI-RADS thyroid ultrasound report" width="100%">
</p>

<p align="center">
  <img alt="Python 3.11" src="https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white">
  <img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-API%20%2B%20WebSocket-009688?logo=fastapi&logoColor=white">
  <img alt="React 18 + Vite 5" src="https://img.shields.io/badge/React%2018-Vite%205-61DAFB?logo=react&logoColor=black">
  <img alt="PostgreSQL 18" src="https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white">
  <img alt="LLM by API or local Ollama" src="https://img.shields.io/badge/LLM-API%20or%20Ollama-111111">
  <img alt="Speech by API or on the machine" src="https://img.shields.io/badge/speech-API%20or%20on%20the%20machine-2E7D32">
</p>

**Voice2RADS** is voice-to-structured radiology reporting for a second screen next to the imaging
machine: the physician dictates in Vietnamese, speech recognition transcribes, findings are extracted
into the structure of the RADS system, the report fills in, missing or conflicting items are flagged,
and the physician confirms, previews and prints. ACR TI-RADS (thyroid ultrasound) is complete;
Lung-RADS (low-dose CT) is a draft that waits for the physicians' review. It assists; the physician
decides.

Reports are stored in the app's own database. Depending on the settings, **audio and transcripts are sent
to an API** or stay on the machine: see
[what leaves the machine](docs/security-and-privacy.md#what-leaves-the-machine).

<p align="center">
  <a href="#product-showcase"><b>Overview</b></a> ·
  <a href="#video-demo"><b>Video demo</b></a> ·
  <a href="#key-features"><b>Features</b></a> ·
  <a href="#system-architecture"><b>Architecture</b></a> ·
  <a href="#getting-started"><b>Getting started</b></a> ·
  <a href="#configuration-and-usage"><b>Guidance</b></a> ·
  <a href="docs/team/contributions.md"><b>Team contributions</b></a> ·
  <a href="docs/README.md"><b>All documents</b></a>
</p>

> [!NOTE]
> The product is built for a hospital workstation and can run without any API. A separate online trial
> for willing testers (fictional data, LLM by API, no GPU) is set up by [deploy/cloudrun](deploy/cloudrun/README.md).
> The [video demo](#video-demo) and the [screenshots](#product-showcase) show the current `develop`
> branch; [Getting started](#getting-started) runs it locally in a few minutes.

**Reading paths.**
*Mentors:* [video](#video-demo) → [workflow](#end-to-end-workflow) → [features](#key-features) → [contributions](docs/team/contributions.md) → [profiles](docs/team/contributions.md#individual-contribution-profiles).
*Users:* [workflow](#end-to-end-workflow) → [demo patients](docs/operations.md#demo-patients).
*Developers:* [onboarding](docs/onboarding.md) → [architecture](docs/architecture.md) → [contributing](CONTRIBUTING.md) → [all documents](docs/README.md).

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
the film in `ui/public/media/`, so the thumbnail opens the MP4 file.</sub>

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
    <td colspan="2" valign="top"><sub><b>How these were captured.</b> A fresh instance of <code>develop</code> (SQLite file database, fictional seed patients, Nhanh engine loaded, Tối ưu engine not loaded) driven by headless Chrome at 1440×900. The SLM call timed out on the capture machine (4 GB GPU shared), so the findings in these screenshots come from the rules alone. The printed header comes from <code>data/templates/report_header.json</code>, whose address and phone numbers were placeholders at the time.</sub></td>
  </tr>
</table>

</details>

## Key features

| Feature | What the physician gets | Built by ([evidence](docs/team/contributions.md#feature-to-contributor-traceability)) |
| --- | --- | --- |
| **Vietnamese dictation** | Two ASR modes (Nhanh: gipformer1.5 Zipformer on CPU, live text, audio stays on the machine; Tối ưu: ElevenLabs `scribe_v2_medical` API, text at stop), switchable mid-dictation; Silero VAD; TI-RADS vocabulary biasing | Phú · Cường · Hoàng |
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
| Domain | Pure Python, one folder per RADS system: scoring, validation, report rendering; TI-RADS also dictation rules | `backend/app/domain` |
| Speech | sherpa-onnx (gipformer1.5-68M Zipformer, CPU), ElevenLabs speech-to-text API, Silero VAD (via faster-whisper) | `backend/app/adapters/asr` |
| Language model | An OpenAI-compatible API (`gpt-6-luna`) or Ollama 0.40.15 serving `qwen3.5:4b`; prompt generated from the ontology | `backend/app/adapters/slm`, `data/forms/<form_id>/prompts/` |
| Knowledge | One form pack per system: ontology (YAML) → schema, rules, prompt | `data/forms/`, `backend/app/forms` |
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
        D["Domain (pure Python)<br/>TI-RADS · Lung-RADS: scoring · checks · report<br/>voice commands"]
        O["Form packs<br/>ontology → schema · rules · prompt"]
    end

    subgraph Adapters["Adapters"]
        ASR["ASR engines<br/>Zipformer (CPU) · ElevenLabs API · Silero VAD"]
        SLM["LLM client<br/>OpenAI-compatible API · Ollama"]
        DB["Report store<br/>SQLAlchemy Core"]
        PD["Patient directory<br/>local (by PID)"]
    end

    PG[("PostgreSQL<br/>patients · reports · events · templates · accounts · consents · voice profiles")]
    OL["LLM<br/>API (gpt-6-luna) or Ollama (qwen3.5:4b)"]
    YAML[["data/forms/&lt;form_id&gt;/ontology.yaml"]]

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

`Audio → speech recognition → transcript → LLM reading (rules as fallback for TI-RADS) →
findings (suggested / confirmed / missing) → scoring by code → report from template →
completeness checks`

- The LLM extracts values; points, levels, categories and recommendations are always computed by code.
- The physician's choices are never replaced by later dictation.
- Normal phrases that were not dictated stay unconfirmed defaults: not mentioned is not normal.

Step by step, with a sequence diagram: [docs/architecture.md](docs/architecture.md#from-speech-to-report).

## Project structure

| Path | Purpose |
| --- | --- |
| `backend/app/` | FastAPI app: API, services, domain (one folder per RADS system), adapters |
| `data/forms/<form_id>/` | Form packs: the fields, wording, thresholds, prompt and templates of a RADS system |
| `ui/` | React + Vite UI, built to `ui/dist` and served by the API |
| `eval/` | Benchmarks and dated results |
| `deploy/`, `docker/` | Online demo and images |
| `docs/` | Documentation, decisions, and the images of this README |
| `video/`, `scripts/` | Source of the intro film; repository scripts |

Which file to edit for which change: [docs/codebase-map.md](docs/codebase-map.md). A new RADS
system: [docs/adding-a-rads-system.md](docs/adding-a-rads-system.md).

## Getting started

### Docker (recommended)

```bash
cp .env.example .env       # set POSTGRES_PASSWORD; the comments explain the rest
make up                    # API + UI, PostgreSQL and Ollama
```

Open http://localhost:8000 (or your `V2R_PORT`) in Chrome or Edge. The first build downloads
the CUDA libraries (~2 GB); later starts take seconds. Requires Docker Desktop with WSL2 and an
NVIDIA driver on Windows. `make down` stops it; cases persist in the `pgdata` volume.

### Local

```bash
cp .env.example .env       # set POSTGRES_PASSWORD and the same password in V2R_DATABASE_URL
make setup                 # once: Python packages, pre-commit hooks, build the UI
make db                    # PostgreSQL in Docker
make run                   # migrations, then API + UI on http://localhost:8000 (API docs at /docs)
```

The app runs without speech models, keys or an LLM: type the dictation and TI-RADS is read by its
rules. Windows has no `make`; the plain commands and a first case are in
[docs/onboarding.md](docs/onboarding.md).

## Configuration and usage

Settings are environment variables with the prefix `V2R_`, each explained in
[`.env.example`](.env.example). The choices behind them are in
[docs/operations.md](docs/operations.md):

| Topic | In short |
| --- | --- |
| [Settings](docs/operations.md#settings) | The most-used variables, and old `V2T_` names |
| [Database](docs/operations.md#database) | PostgreSQL, migrations, pgAdmin, backup |
| [Speech](docs/operations.md#speech) | **Nhanh** stays on the machine; **Tối ưu** sends the audio to an API |
| [Language model](docs/operations.md#language-model) | An API, a local Ollama model, or off |
| [Demo patients](docs/operations.md#demo-patients) | 20 fictional patients; PID 24010501 has an earlier study |

Workflow: **Tạo ca mới** → type the PID → **Tạo và mở** → choose Nhanh or Tối ưu → turn on the
microphone (or F9) → dictate → watch the transcript and report → click a choice to confirm or correct
a finding → check the reminders → **Hoàn tất** → A4 preview → **In báo cáo** (status becomes
**Đã in**). Scripts to try, with expected results:
[docs/manual-tests/three-templates.md](docs/manual-tests/three-templates.md).

## Development and deployment

Branch from `develop`, run `make check` and the UI tests, open a pull request:
[CONTRIBUTING.md](CONTRIBUTING.md). Tests and benchmarks:
[docs/testing-and-evaluation.md](docs/testing-and-evaluation.md).

The app is made for a workstation next to the imaging machine. What to settle before hospital use is in
[docs/operations.md](docs/operations.md#deploying) and
[docs/security-and-privacy.md](docs/security-and-privacy.md); the online demo is in
[deploy/cloudrun](deploy/cloudrun/README.md) and is not a hospital deployment. When something fails:
[Troubleshooting](docs/operations.md#troubleshooting).

## Known limitations

- The LLM can miss or misread a finding, including a negation ("không có vi vôi hóa"). Most denied
  findings are left empty with a reminder, not all; the physician must check every value
  ([known problems](docs/handover.md#known-problems)). The TI-RADS rules that replace it when it is off
  are tuned on synthetic scripts and miss unusual phrasing.
- A local `qwen3.5:4b` was the best local model on clean text in the SLM benchmark
  (`eval/results/2026-11-07-slm-benchmark.md`); on a 4 GB GPU Ollama runs part of it on the CPU, which
  is slow.
- Speech and language models were measured on synthetic dictation, not on real cases; Lung-RADS has no
  benchmark yet.
- In the Nhanh mode, VAD is Silero (energy-based without faster-whisper); a line ends after a 1.0 s pause, and
  continuous speech is cut at 12 s, sometimes inside a measurement.
- The microphone path was tested in the browser with a recording fed into the audio pipeline;
  a real microphone was not available in the test environment.
- No image analysis: reminders only reflect what was dictated, typed or confirmed.
- The report header (`data/templates/report_header.json`) is the one of Vinmec Times City, with no fax or
  emergency number; the logo is `ui/public/assets/logo.svg`.
- No roles and no HIS/RIS/PACS integration (out of MVP scope). Two people may open one case; a change made
  on an outdated screen is refused, not merged.

---

## Team

| Member | GitHub | Main areas (from the [analysis](docs/team/contributions.md)) |
| --- | --- | --- |
| **Lê Hoàng Thiên Phú** | [@thienphu7](https://github.com/thienphu7) | Architecture and MVP, ontology and scoring, ASR and SLM pipeline, PostgreSQL, accounts and consent, voice commands, benchmarks, intro film |
| **Bùi Tiến Cường** | [@cuongwork](https://github.com/cuongwork) | Extraction and report correctness, voice profiles and enrollment, audio and logging fixes, SLM benchmark results |
| **Nguyễn Hải Hoàng** | [@hoang9605](https://github.com/hoang9605), [@hoang9605-2](https://github.com/hoang9605-2) (one person, two accounts) | Workspace redesign, case list and history, landing page, physician-confirmed TR level, code review |

## Team contribution and development analytics

Who contributed what, with feature ownership, traceability to pull requests, individual profiles and
the method: [docs/team/contributions.md](docs/team/contributions.md).

## Further documentation

The index by role and by topic is [docs/README.md](docs/README.md). Taking the project over? Start with
[docs/handover.md](docs/handover.md).
