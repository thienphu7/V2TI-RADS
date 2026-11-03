# React workspace migration implementation plan

Goal: Preserve the current local prototype workflow in a readable React + TypeScript UI.
Architecture: ui/web uses HTTP to a separate local FastAPI adapter in ui/web_api.py. Reuse existing Python state and immutable SQLite archive, without changing clinical logic or production API contracts.
Design: flat white panels on slate background, blue actions, dark 16–17px body text, 20px sections, 46px controls, responsive editor/listening columns. Compact status colors, explicit simulation chip, expandable tools/navigation.
Constraints: retain old Streamlit and dirty checkout; no deployment/commit. Synthetic data only. Preserve missing values, physician edits, stable IDs, revision checks, error visibility and current export.

- [x] Add HTTP adapter tests: stale revision/wrong session, protected manual edit/proposal, benchmark, retry, PID requirement, immutable persistence and metadata.
- [x] Implement adapter with serialized mutations and expected-revision guards; reuse state, samples, labels, templates and SQLite.
- [x] Build React workspace/components/types/API client with serialized mutations, error recovery, transcript animation and all current controls.
- [x] Add archive management, current revision preview/download and responsive styling.
- [x] Run pytest, scoped lint, TypeScript/Vite build; verify local desktop/mobile UI where browser can reach host.
- [x] Update run guide, Makefile, conference and session report with actual evidence.

Verification commands: python -m pytest ui/tests backend/tests -m "not model" -q; npm --prefix ui/web run build; python -m ruff check ui/web_api.py ui/tests/test_web_api.py; git diff --check.
Review focus: stale requests must not mutate new revisions, failed persistence must not claim saved, unsaved UI buffers survive network errors, late recording response must not overwrite edits, archived snapshots stay immutable.
