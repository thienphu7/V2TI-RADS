# Compact responsive workspace implementation plan

Goal: Implement the approved compact workspace without losing existing controls or edits.
Architecture: Existing React/TypeScript components and CSS, current HTTP interface unchanged.
Tech Stack: React, TypeScript, Vite, Vitest.
Spec: docs/superpowers/specs/2026-11-04-compact-workspace-design.md

## Tasks
- [x] Field interaction: add regression tests for one chooser at a time, Escape/outside dismissal, failed option save participating in flush, custom entry persistence. Remove global editing prop and implement bounded local chooser with keyboard support.
- [x] Workspace: remove global mode/shortcuts, make pending navigation open option fields, pair physician/system classification, move preview full-width and existing actions to persistent toolbar. Keep completion conditions and API commands.
- [x] Responsive CSS/header: compact rows and header, desktop 65/35, single column below 1100, narrow fields below 768 and in PACS, visible navigation and recorder controls, safe toolbar and print isolation.
- [x] Verification: run focused and full frontend tests, build and Python non-model tests. Inspect actual browser viewports and fix overflow/interaction regressions. Review full diff and update conference/session report.

## Constraints / review focus
Do not change clinical values or infer missing values. Preserve dirty edits across chooser closing and view changes. No push/deploy. Preserve recorder mounting while changing CSS layouts. Avoid clipping preview, toolbar, focus, popovers or dark/A4 content. In-place execution on clean demo baseline per current user workflow.

## Execution evidence and limitations
- Field regressions were observed failing before fixes: one chooser, Escape/outside dismissal, failed-option flush, real pointer blur save, delayed focus ownership.
- Workspace regression confirmed printing previously ran before A4 mounted; printing now follows the preview render and reviewed revision.
- Final npm --prefix ui/web test: 27 tests passed in 7 files.
- Final npm --prefix ui/web run build: TypeScript and Vite passed.
- python -m pytest ui/tests backend/tests -m "not model" -q: 25 passed, one existing Starlette/httpx deprecation warning.
- git diff --check: passed.
- Browser DOM/screenshot checks at effective CSS widths 1920, 1365, 1024, 720, 420 and 320. No horizontal form overflow after fixing 320px navigation. PACS tested at desktop width, dark chooser and white A4 paper verified; fit/100% preserves scroll within preview. Viewport override reset.
- Independent reviewer identified two P2 interaction issues; both reproduced with userEvent tests, fixed and re-reviewed. No outstanding important findings from that review.
- Exact Windows 125%/150% scaling and physical printing NOT RUN; browser viewport checks are not evidence of those checks. Clinical/provider integration outside scope. No commit/push/deploy.
