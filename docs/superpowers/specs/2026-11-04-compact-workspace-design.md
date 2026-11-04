# Compact responsive workspace design

Approved by user request to implement the final discussed layout on 2026-11-04.

Intent: Reduce scrolling and pointer travel for ultrasound physicians without removing current information or functionality, except the explicitly retired global editing mode and F2 shortcut.

Approaches: Retain two columns (selected), three columns (rejected: laptop crowding), workflow tabs (rejected: comparison requires switching).

Desktop: compact identity/header; draft 65%, recording/transcript/pending/safety 35%; full-width report preview; persistent completion toolbar. At widths below 1100px use one column with recording controls easily accessible, keep draft before safety content in reading order. Below 768px use one field per row. PACS forces the narrow layout regardless of window size. Keep A4 print styles isolated.

Fields: 15–16px content, 13–14px labels, 36–40px minimum pointer targets. Remove global edit button/mode and F2/Ctrl+E/E edit shortcuts. Each option field opens its own bounded chooser; desktop floating chooser does not expand rows, narrow layouts inline. Escape/outside click close without discarding unsaved edits. Keep arbitrary text entry, missing states, physician/system distinction, dirty-save protection, failed-save retry and keyboard access.

Preserve: all options and clinical behavior, pending navigation, multiple nodules, recording lifecycle, shortcuts F4/F8/F9, archive/filter/export functionality, light/dark and PACS. No backend, clinical or provider changes.

Validation: field and workspace interaction tests, TypeScript/build, existing UI/backend tests, browser viewport checks at 1920x1080, 1366x768, intermediate and narrow widths, PACS and enlarged text. Record any unavailable checks as NOT RUN.
