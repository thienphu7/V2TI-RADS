# Cloud ASR + LLM pipeline Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run TI-RADS dictation on ElevenLabs `scribe_v2_medical` (whole pass at stop) and
`gpt-6-luna` as the only source of draft values, rules as fallback, then measure it through the
app and report the in-app edit rate.

**Architecture:** A new `cloud` ASR mode records a dictation pass and transcribes it once at stop
through a new ElevenLabs adapter; sentences become transcript segments, so the existing SLM run,
evidence and history are unchanged. `ReportService._with_slm` shows the SLM answer alone (rules
only on SLM error/off). A replay script drives the running app over its WebSocket to measure
latency, cost and edits; a management command aggregates `Override` vs `suggestion`.

**Tech Stack:** FastAPI, httpx, pydantic-settings, React/Vite UI, pytest.

**Spec:** `docs/superpowers/specs/2026-12-08-kpi-benchmark-design.md` (Part 2, Part 3, Addendum).

## Global Constraints

- ElevenLabs: `POST https://api.elevenlabs.io/v1/speech-to-text`, header `xi-api-key`, form
  `model_id=scribe_v2_medical`, `language_code=vi`, `keyterms` = app hotwords (lower case, ≤100),
  `tag_audio_events=false`, `diarize=false`; audio sent as WAV 16 kHz mono PCM16.
- Keys are settings (`V2T_ASR_CLOUD_API_KEY`, `V2T_SLM_API_KEY`), never logged or stored.
- ASR call: 2 retries on 429/5xx/transport errors; then fall back to the local fast engine if
  it is ready, else error `ASR_CLOUD_FAILED`.
- Voice commands are OFF in `cloud` mode.
- `slm_sole_source=True` (default): SLM answer alone; rules shown only when the SLM is off or
  answered with an error; while it is queued/running the nodule and gland fields wait.
- UI copy is Vietnamese; repo docs English.

## Review Focus

- A pass with only silence or a 0-byte buffer: no API call, no segment, no error.
- Socket closed without "stop" (tab closed): the recorded pass is still transcribed and stored.
- Pause then resume within one pass: audio during pause is not sent.
- ASR API down and no local engine: one clear error, the case is unchanged.
- SLM answer for an older transcript (physician edited a line meanwhile): rules are not mixed
  into the stale answer; status shows queued again.

---

### Task 1: ElevenLabs adapter

**Files:** Create `backend/app/adapters/asr/elevenlabs.py`; Test
`backend/tests/unit/services/test_asr_cloud.py`.

**Interfaces — Produces:**
- `@dataclass(frozen=True) class Line: text: str; start_s: float; end_s: float`
- `def sentences(words: list[dict], text: str) -> list[Line]` — group ElevenLabs `words`
  (`type == "word"`) into sentences ending in `.`, `?`, `!`, `;` or a gap ≥ 1.5 s; without words,
  split `text` on the same punctuation with times 0.
- `class ElevenLabsAsrEngine` (`LocalAsrEngine`): `name = "elevenlabs-scribe_v2_medical"` (from
  model), `load()` raises `ValueError` without a key, `unload()` no-op,
  `async transcribe(audio, sample_rate_hz, context="") -> str`,
  `async transcribe_lines(audio, sample_rate_hz) -> list[Line]`, `is_cloud = True`.

- [ ] Tests: request carries model, language, keyterms, WAV header; `sentences` splits on
  punctuation and gaps and keeps decimals (`3.7`); 503 then 200 → one retry, result; three 503
  → raises `AsrCloudError`; key never in error messages.
- [ ] Implement; run `uv run --all-extras pytest backend/tests/unit/services/test_asr_cloud.py`.

### Task 2: settings and the `cloud` engine slot

**Files:** `backend/app/core/config.py`, `backend/app/schemas/asr.py` (`EngineMode.CLOUD`),
`backend/app/services/asr_engines.py`, `backend/app/messages/vi.py`, `.env.example`; Test
`backend/tests/unit/services/test_asr_engines.py`.

- Settings: `asr_cloud_api_key: str = ""`, `asr_cloud_model: str = "scribe_v2_medical"`,
  `asr_cloud_timeout_s: float = 120.0`; `asr_modes` accepts `cloud`.
- Slot: label "Đám mây", device "API · ElevenLabs", unavailable with reason when no key.
- `AsrEngineManager.local_fallback() -> LocalAsrEngine | None`: a ready non-cloud engine.
- [ ] Tests: `cloud` offered only when named in `V2T_ASR_MODES`; unavailable without key; fallback
  returns the ready fast engine.

### Task 3: whole-pass dictation session

**Files:** `backend/app/services/dictation.py` (`class PassSession`),
`backend/app/api/v1/asr.py`; Test `backend/tests/unit/services/test_dictation.py`.

- `PassSession(engine, on_final, on_error, on_state, fallback)` with `feed`, `flush`, `close`,
  `now()`; buffers PCM; `flush()` transcribes the buffer once with `transcribe_lines`, calls
  `on_final(i, line.text, start+line.start_s, start+line.end_s)` per line, clears the buffer. On
  `AsrCloudError`, replays the buffer through a `DictationSession` on `fallback` if given.
- WebSocket: `cloud` mode uses `PassSession`, commands OFF, sends `{"type":"state","state":
  "transcribing"}` before transcribing; `pause` stops buffering without flushing.
- [ ] Tests: lines stored in order with times; empty buffer → no call; API failure → fallback
  engine decodes; no fallback → `on_error("ASR_CLOUD_FAILED", …)`; close without stop transcribes.

### Task 4: SLM as the only source

**Files:** `backend/app/core/config.py` (`slm_sole_source: bool = True`),
`backend/app/services/reports.py` (`_with_slm`); Test `backend/tests/unit/services/test_slm.py`.

- Ready answer → `merge_slm(<empty ExtractionResult>, ex, source)`; queued/running → empty
  extraction; error/off → rules (status unchanged). `slm_sole_source=False` keeps today's merge.
- [ ] Tests for the three states and the flag off.

### Task 5: UI

**Files:** `ui/src/workspace/DictationControl.jsx`, `ui/src/audio/dictation.js`,
`ui/src/views/Workspace.jsx`.

- Mode `cloud`: label "Đám mây", hint "Chính xác nhất, có chữ sau khi dừng"; state
  `transcribing` → "Đang chuyển giọng nói…"; `stop()` waits up to 90 s in this state.
- [ ] `npm --prefix ui run build`; `npm --prefix ui test`.

### Task 6: deployment defaults and consent

**Files:** `deploy/cloudrun/deploy.ps1`, `deploy/cloudrun/README.md`, consent notice text
(`backend/app/messages`), `.env.example`.

- Demo: `V2T_ASR_MODES=cloud,fast`, default `cloud`; `V2T_SLM_BACKEND=openai`,
  `V2T_SLM_BASE_URL=https://api.openai.com/v1`, `V2T_SLM_MODEL=gpt-6-luna`,
  `V2T_SLM_REASONING_EFFORT=low`; secrets `v2t-asr-cloud-api-key`, `v2t-slm-api-key`.
- Cloud consent variant says the audio goes to ElevenLabs and the transcript to OpenAI.
- [ ] Existing consent tests updated; `make check`-equivalent lint passes.

### Task 7: measure through the app

**Files:** Create `eval/e2e/replay_app.py`.

- Against a running app (URL arg, login with a seeded test account from the project's seed),
  per test case: create a case, open the dictation WebSocket in `cloud` mode, send the recording's
  PCM, send `stop`, poll the report until the SLM state is `ready`/`error`; record stop→ready
  seconds, then score the report contract with `run_e2e.edits_of` and `score_case`.
- Output `eval/results/e2e/app/app_per_case.csv` and a summary line like `run_e2e`.
- [ ] Run on the 38 test cases; add the results to a new report section.

### Task 8: in-app edit rate

**Files:** `backend/app/manage.py` (command `edit-rate`), service helper in
`backend/app/services/reports.py`; Test `backend/tests/unit/services/test_edit_rate.py`.

- For finalized cases: fields whose `Override.value != Override.suggestion` / fields in the
  template; per case mean and overall, grouped by ASR engine and SLM model; no identifiers.
- [ ] Tests on stored fixture cases.
