# Interactive synthetic demo implementation plan

Goal: Deliver all eight workflow stages and scenarios A–E in the existing Streamlit UI.
Architecture: Python dataclass state, immutable operation snapshots, deterministic synthetic fixtures, separate rendering. No backend imports or clinical inference.
Tech stack: Existing Python / Streamlit / pytest; no new runtime dependencies.
Spec: User-supplied Pasted text.txt, 2026-11-03, full local UI demo request.

## Constraints and decisions
- Work in E:\V2TI-RADS, preserve existing edits, no commit/push/deployment.
- Vietnamese interface; English code identifiers/docs. UI-only copy stays in ui/demo.
- Light teal existing visual language, native accessible labeled widgets, two columns.
- Every changed field/transcript increments revision and clears review; checks become stale.
- Frozen pending operation contains session, revision and fixture payload; reject mismatches.
- Export builds from current state; include missing, stale, unsupported assessments and review status.
- No clinical scoring engine; fixture labels cease applying after feature/transcript changes.

## Tasks
- [x] 1. ui/tests/test_demo_state.py: test edit/review/export, wrong session/revision, retry, transcript mismatch, replay dedup and protected fields. Run failing tests, implement ui/demo/state.py and fixtures.py, run tests.
- [x] 2. ui/tests/test_demo_app.py: AppTest full workflow and reruns. Implement ui/app.py and ui/demo/views.py with input, transcript, editor, evidence, checks, replay, review/export. Run tests.
- [x] 3. Run full pytest, scoped ruff/mypy, local Streamlit browser inspection. Fix evidenced issues. Write docs/DEMO.md and conference/session handoff.

## Review focus
- Switching nodules must preserve edits: AppTest switch-and-return.
- Reset must clear widget buffers and replay proposals: new session namespace plus reset test.
- Late response after a new case: retain only explicit test envelope across cases, reject it.
- Replayed final segment duplicate: idempotent including revision and proposals.
- Preview and downloads: use one current snapshot serializer, review revision refreshed on rerun.

## Execution ledger
- Planning: user explicitly opted out of nonblocking questions; proceed inline.
- Design lookup: healthcare accessible dashboard palette fits; use existing teal, local system fonts to avoid network dependency.

- Completed: 10 UI/state tests plus 1 backend test pass; scoped ruff/format/mypy pass. Browser flow and TXT download verified.
- Review: independent reviewer found no important issues; proposal-dismissal warning/review edge reproduced and fixed with a regression test.
- User follow-up: compact physician-facing layout, one small simulation label, collapsed technical/demo controls; primary functionality retained.
- Limitations: real microphone/upload, minimum Python/Streamlit versions and browser JSON download not exercised.
