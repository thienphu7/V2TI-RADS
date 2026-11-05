# 2. React UI served by the API instead of Streamlit

## Status
Accepted (CONVENTIONS.md updated in `docs/update-conventions`)

## Context
The MVP runs on a second screen next to the ultrasound machine. The physician dictates,
watches a realtime transcript (partial vs final text), and corrects findings with one click.
Requirements: microphone streaming, partial transcripts that update in place, no page
reloads or jumps while the report updates, an A4 print preview using the browser's print
dialog, and nothing leaving the machine.

Streamlit reruns the whole script on every interaction, which redraws the page while the
physician is reading, has no built-in microphone streaming, and makes an in-place partial
transcript and a print-only page awkward.

## Decision
- `ui/` is a React + Vite app. `npm run build` produces static files in `ui/dist`, which
  FastAPI serves at `/`; `npm run dev` (port 5173) proxies `/api` to the backend for hot
  reload. React + Vite rather than Next.js: there is no server rendering to gain when FastAPI
  serves the files.
- The UI talks to the backend only through `/api/v1` (REST) and one WebSocket
  (`/api/v1/reports/{report_id}/dictation`) for audio.
- The microphone is captured with an AudioWorklet, downsampled to 16 kHz PCM16 in the
  browser and streamed to the local backend, which runs VAD and the selected local ASR
  engine (one loaded at a time).
- Docker: one image builds the UI and runs the API with the ASR libraries; models are mounted
  read-only from the host, the GPU is passed through (Docker Desktop + WSL2 on Windows).

## Consequences
- One process (`make run`, or `make up` in Docker) serves the API and the UI.
- Building the UI needs Node.js; running the built app does not.
- UI code is not covered by ruff/mypy/pytest; backend behaviour it relies on is covered by
  API tests.
