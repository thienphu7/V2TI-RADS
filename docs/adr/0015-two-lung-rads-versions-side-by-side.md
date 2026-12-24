# 15. Two Lung-RADS versions stand side by side

Date: 2026-12-24

## Status

Accepted (project owner, 2026-12-24, with the
[design to complete Lung-RADS](../superpowers/specs/2026-12-24-lungrads-completion-design.md)).
Applies [ADR 0012](0012-rads-form-packs-llm-only.md) (one form id per standard version) and
[ADR 0014](0014-rads-systems-behind-one-interface.md) to a second version of the same system.

The clinical content of `lungrads-2026` is **not** accepted by this record. It is a draft that waits for
the physicians.

## Context

The ACR released Lung-RADS v2026 in November 2026. It changes measuring, growth, many category
rows and some management texts. Reports exist with v2022, and the department has not said when it moves.
Rewriting the pack in place would change what a saved `lungrads-2022` report means.

## Decision

1. **A second form.** `lungrads-2026` is a pack of its own in `data/forms/lungrads-2026/`: fields, table,
   wording, prompt, templates and open questions. `lungrads-2022` stays as it is.
2. **One domain package.** Two versions of one system are not two systems. `domain/lungrads/` keeps one
   flow (`assess.py`), one set of lesion rules (`lesion.py`), and one module per version for what the ACR
   changed: `table_2022.py`, `table_2026.py`. The pack's `rules_version` picks the module; an unknown one
   stops the start. Inputs, checks, report and layout are shared and follow the fields the pack has.
3. **A report keeps its form.** It is shown, corrected and printed with the version it was made with,
   also when `V2R_FORMS` no longer lists it. Only new reports need an offered form.
4. **Shared stored keys.** Both versions save under `lungrads` and `lungrads_extraction`, with additions
   only. No migration.
5. **Provisional until confirmed.** No default setting, deployment or demo lists `lungrads-2026` before
   the physicians confirm it; a test holds this. Where the ACR text leaves a gap, the engine applies a
   proposed rule and marks the category as waiting for review (`assessment.awaiting_review`).
6. **Half a millimetre.** The ACR asks for whole millimetres and does not say how to round a half. Both
   readings are computed and the higher category is shown, marked (P8). The choice is `READINGS` in
   `table_2026.py`, one line to change once question P-2 is answered.

Not chosen: replacing v2022 (saved reports would change meaning), a copy of the package (two places to
fix each fault), one table with a version column or a general rule engine (harder to read against the ACR
page than two plain tables).

## Consequences

- Each table is checked row by row against its own pack by the same test.
- A fix in the shared flow reaches both versions. A test that saved 2022 reports print unchanged guards it.
- To move the department: the physicians answer the open questions, the pack loses `-draft`, and
  `V2R_FORMS` lists `lungrads-2026` before `lungrads-2022`. Drop `lungrads-2022` from the list once no
  draft with it is open: the LLM reads only the dictation of offered forms.
- The two packs repeat the fields and phrases that did not change. A wording fix may have to be made twice.
