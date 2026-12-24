# Lung-RADS completion: plan for rows 1, 4, 5 and 6

Design: [2026-12-24-lungrads-completion-design.md](../specs/2026-12-24-lungrads-completion-design.md)
(approved). Rows 2 and 3 (evaluation, reading) are another branch.

Four stacked pull requests, merged in this order. Each one is based on the one before; its base must be
changed to `develop` before it is merged.

| Order | Row | Branch | Tests first |
| --- | --- | --- | --- |
| 1 | 1: the report follows its findings (A1–A9) | `fix/lungrads-report-rules` | Every value of every field in both templates: printed or named, no normal sentence over it |
| 2 | 4: engine inputs (B1–B6) | `feat/lungrads-engine-inputs` | Growth at 365/366/367 days and either side of 1.5 mm; dates; S for a mass in another organ |
| 3 | 5: readable bar, edit rate (C4, C5) | `fix/lungrads-bar-text` | The bar with a response recorded from the API; the edit rate names the Lung-RADS model |
| 4 | 6: `lungrads-2026` as a draft pack | `feat/lungrads-2026-draft` | Each row of the table on both sides of its limits; a 2022 report unchanged when only 2026 is offered |

Rules for all four: TI-RADS output and golden files do not change; a changed Lung-RADS golden line is shown
in the pull request for a physician to review; no question of the physicians is answered in code. What waits
for an answer is marked "chờ bác sĩ duyệt".
