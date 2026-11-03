# Local interactive demo

Run from the repository root (no backend or model service required):

```powershell
cd E:\V2TI-RADS
python -m streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false --theme.base light --theme.primaryColor '#087f80'
```

Open http://127.0.0.1:8501. The current machine was verified with Python 3.14.7 and Streamlit 1.66.1. Dependencies were already installed; no runtime dependency was added. For a clean environment, the existing UI extra can be installed/run with `uv run --extra ui streamlit run ui/app.py --server.address 127.0.0.1 --server.port 8501 --theme.base light`. Python 3.11 and the minimum supported Streamlit version were not runtime-tested in this session. Older versions without `audio_input` show the upload/demo alternative.

## Physician-focused layout

The default view prioritizes the structured draft, selected nodule, transcript and actionable checks. One small simulation label remains visible. The sidebar **Công cụ trình diễn → Kiểm thử từng bước** selects A–E while keeping the same single-button recording workflow. Changing scenario begins a new isolated session. A runs both segments; B plays only N1 and leaves N2 blank for physician entry; C demonstrates an explicit simulated provider failure, then resumes through **Thử lại**; D rejects a stale N1 response while retaining the edited size; E uses shorter segments that can be paused and reviewed. The legacy staged screen is no longer the stepwise mode.

The app is entirely synthetic. It does not call ASR/LLM or implement clinical scoring rules. The supplied points/classifications are unreviewed presentation fixtures. A clinician's dictated classification is separate. After edits make the fixture inapplicable, its assessment is removed instead of recomputed. Unmentioned data remain blank, including normal findings and conclusions.

## Five-minute presentation script

1. **0:00–0:45 — Normal flow (A).** Keep **Kiểm thử từng bước** off. Click **Ghi âm**. The waveform and temporary transcript progress, then N1/N2 finalize into the editable draft automatically.
2. **0:45–1:45 — Edit and review.** Edit N1 size; the change stays through the second segment. Inspect the finalized transcript and preview/export the current revision.
3. **1:45–2:30 — Missing data (B).** Open **Công cụ trình diễn**, enable **Kiểm thử từng bước**, select B, then click **Ghi âm**. The sequence stops after N1; N2 remains unrecorded and can be entered manually.
4. **2:30–3:15 — Retry (C).** Select C and click **Ghi âm**. Read the visible failure, click **Thử lại**, and observe the same listening control resume.
5. **3:15–4:00 — Stale result (D).** Select D and click **Ghi âm**. The report holds a physician-edited N1 size; the older N1 result is rejected and the edit remains.
6. **4:00–5:00 — Segments (E).** Select E and click **Ghi âm**. Each segment finalizes sooner. Pause/resume and inspect the current draft after each segment.

## State and safety boundaries

- `ui/demo/state.py`: stable case/session/nodule identities; field-level provenance; manual edit tracking; immutable operation envelopes; revision checks; review/validation metadata; replay deduplication/proposals; current-state serializers.
- `ui/demo/fixtures.py`: synthetic dictation and fixture assessment labels only.
- `ui/demo/views.py`: retained staged widgets; `ui/prototype.py`: one-click presentation; `ui/listening.py`: scenario/session merge; `ui/app.py`: entrypoint.
- Text edits save on blur/Enter; switching nodules rehydrates from report state. A changed transcript blocks fixture extraction until restored. Existing draft values are preserved and marked stale.
- New case/reset clears old state and widget buffers. Only an explicitly held late-response envelope survives a case switch for scenario D; reset removes it too.
- Resolving a replay proposal also advances revision, because exported warnings change, even when rejecting it.
- Microphone/upload records the input type only in the report state. Streamlit's upload widget holds bytes in process memory; the app does not write audio to disk or send it to a provider. Real recording/upload was not exercised during verification.
- State is per browser session, in memory. Reloading/disconnecting/restarting can lose a case. Export before leaving. No database, login, HIS/EMR, clinical approval, DOCX/PDF or real streaming.

## Verification

```powershell
python -m pytest ui/tests backend/tests -m 'not model' -q
uvx ruff check ui
uvx ruff format --check ui
uvx mypy ui/demo ui/app.py
```

The repository's default pytest configuration currently discovers only `backend/tests`; explicitly include `ui/tests` as above. The existing Makefile's `ui` target assumes Streamlit is installed; use the explicit commands above for the UI extra and light theme. Scoped lint/type checks do not certify unrelated scaffold code.

## Completed report manager

Use **Báo cáo đã hoàn thành** in the sidebar. The manager provides search by case/patient/doctor/content, date filters, newest/oldest/case ordering, 10-row pages, read-only revision detail, TXT/JSON downloads, internal notes and recoverable trash/restore. Current draft is retained when switching views.

Completed synthetic reports now persist in `.local/demo-reports.sqlite3` on this machine, independently of Streamlit browser sessions (supersedes the earlier session-only history limitation). The directory is ignored by Git. The local store is a single-user prototype archive; no authentication, shared hospital storage or live clinical backend is implemented. Existing in-session snapshots migrate when opening the manager. Archived report contents are immutable; notes/trash state are stored separately. There is no permanent-delete control.

## React + TypeScript workspace (2026-11-03)

The default UI is now `ui/web` (React + TypeScript + Vite). The local synthetic
HTTP bridge is `ui/web_api.py`; it reuses the existing revision-safe Python
state and `.local/demo-reports.sqlite3` archive. No real microphone, ASR, LLM or
clinical rule service is added by this migration. The small simulation label
remains visible. Legacy Streamlit source and archive contents are preserved.

From the repository root:

```powershell
npm --prefix ui/web ci
npm --prefix ui/web run build
python -m uvicorn ui.web_api:app --host 127.0.0.1 --port 8502 --no-access-log
```

Open http://127.0.0.1:8502. Build before starting the Python server so the static
mount exists. `make ui-build` and `make ui` are the corresponding targets.
For frontend development, run the API above, then `npm --prefix ui/web run dev`
in another terminal (http://127.0.0.1:5173; Vite proxies `/api/demo` to port 8502).
Legacy UI: `make ui-legacy` or `python -m streamlit run ui/app.py`.

Feature parity: editable PID; new session; three report templates; synthetic
record/pause/resume/stop/retry; waveform only while recording; fixed transcript
viewport; original A–E scenarios and 180 benchmark inputs; dynamic nodules;
evidence and manual edits; missing-field checklist; conflict accept/keep;
transcript editing and stale checks; preview/current-revision TXT+JSON; immutable
completion; archive search/PID/inclusive date range/presets/sort/pagination;
notes, recoverable trash/restore; collapsed bottom-right page navigation.
Reference benchmark reports remain separate and never fill the draft.

Fields save on blur. Unsuccessful edits stay visible with retry; exports and
navigation flush pending edits first. A browser session retains its active
session ID across reloads, but unsaved typing is not durable. Active drafts are
server memory and are lost if this local single-process server restarts;
completed reports remain in SQLite. Do not use multiple workers or expose this
unauthenticated synthetic prototype publicly. There is no silent live-provider
fallback. Streamlit's active in-memory draft is not imported; its completed
SQLite records are directly available.

Validation:
`python -m pytest ui/tests backend/tests -m "not model" -q`,
`npm --prefix ui/web test`, `npm --prefix ui/web run build`.
The default production API at `/api/v1` remains unchanged. This local bridge
uses `/api/demo` only; it is not a clinical/API-contract replacement.
