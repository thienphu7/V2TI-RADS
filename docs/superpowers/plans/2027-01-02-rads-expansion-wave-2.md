# RADS expansion, wave 2: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans (inline). Steps use checkboxes.

**Goal:** the rest of the shared kit (report, system class, UI, evaluation) and the decision tables of PI-RADS,
O-RADS and LI-RADS. After this wave a system is ready to be joined up in one small PR (wave 3, steps c and d).

**Architecture:** the decision tables are Python, one package per system, that take the effective values and give
`LesionResult` and `ExamResult`; the rule rows of the pack are checked against them by test, never executed
(ADR 0014). The kit prints any pack from its `report` block and turns results into a case view.

**Tech stack:** Python 3.11, Pydantic 2, FastAPI, pytest; React, Vitest.

**Spec:** [2027-01-01-rads-expansion-design.md](../specs/2027-01-01-rads-expansion-design.md).

## Global constraints

Those of [wave 1](2027-01-01-rads-expansion-wave-1.md). In addition: a stacked PR says so in its first line, and
its base is changed to `develop` before it is merged.

## Pull requests

| Task | Branch | Base | Content |
| --- | --- | --- | --- |
| 1 | `feat/pirads-rules` | develop | PI-RADS table, volume and PSA density |
| 2 | `feat/orads-rules` | `data/orads-pack` | O-RADS table, menopause, management of each lesion |
| 3 | `feat/lirads-rules` | `data/lirads-pack` | LI-RADS applicability, steps, table, growth, ancillary features |
| 4 (K2) | `feat/pack-report` | develop | `report` block, `lesions` block, renderer, safety tests over every pack |
| 5 (K3) | `feat/pack-checks` | K2 | Axes per field, reminders every pack gets (constraints, missing, denied, not printed, centimetres) |
| 6 (K3) | `feat/pack-system` | 5 | `PackSystem`, templates physicians edit, `fake-rads-1` on the kit |
| 7 (K5) | `feat/pack-ui` | develop | Category bar, lesion level, template editor texts, history row, order name per form |
| 8 (K6) | `test/pack-eval` | 6 | One scorer for every pack; no paid run |

K3 is two PRs because its two halves together pass 800 lines.

## Interfaces

```python
# domain/<system>/assess.py — pure; `values` are effective values by concrete path, None = not known
def assess(values: Mapping[str, FieldValue], ids: Sequence[int], ...) -> tuple[dict[int, LesionResult], ExamResult]
```

- The table sets `computed_category`, `complete`, `missing`, `notices`, `rules`, `awaiting_review`, `applicable`,
  and `management` only where it depends on more than the category (O-RADS).
- `PackSystem` sets `category`, `category_source`, `label` and the remaining `management`. The physician's confirmed
  category always wins.
- `ExamResult.measures`: values code computed for the exam, by the path of the field they stand in for
  (`prostate.volume_ml`). The report prints one only where the field itself is empty.

```python
# domain/common/pack_report.py
@dataclass(frozen=True)
class PackReportContext: template, order, fields, nodule_ids, onto, layout: PackReport, lesions, exam, name, ...
def render_pack_report(ctx: PackReportContext) -> ReportDocument
def unprinted(ctx: PackReportContext, doc: ReportDocument) -> list[str]
# domain/common/pack_checks.py
def pack_issues(...) -> list[Issue]
# services/rads/pack_system.py
class PackSystem: load(forms_root) -> Self; score(values, ids, report, patient)   # the one method a system writes
```

## Review focus

1. A lesion with one missing input gives no category, and the exam gives none either, also when another lesion is complete.
2. An abnormal value never prints the normal sentence of its section, also with a template the physician reworded.
3. A physician's category that differs from a complete computed one blocks signing until confirmed, as in Lung-RADS.
4. "Không đánh giá được" (X) is not "not mentioned": the first is an input, the second is missing.
5. A size dictated in centimetres and stored as millimetres ("3 phân" → 3) is reminded.

## Tasks

Each: tests first, then code, `make check` in parallel parts, commit, PR.

- [ ] **1–3, rules.** Every combination of the inputs the table reads, on both sides of each size limit, gives the
  category of the one pack row that holds, and its id. Every pack row is reached. Missing inputs are named one step
  at a time. Notices and measures have a test each.
- [ ] **4, report.** Over every pack with a `report` block: each value of each field, set alone, is printed or listed
  as not printed; an abnormal value never comes with the normal sentence; the normal conclusion needs no lesion, a
  complete exam and the physician's statement. Over a test pack: reworded and switched-off sections, hand-edited
  sections, defaults.
- [ ] **5, checks.** Three axes in registry and schema for a field that names them, unchanged Lung-RADS schema; each
  constraint form (`if`, `forbid`, `require`, size against a threshold); "3,2 cm" read as 3.2 is reminded, as 32 is not.
- [ ] **6, system.** The contract test passes with `fake-rads-1` built on the kit; a custom template that lacks a
  section is refused; the physician's category wins.
- [ ] **7, UI.** A history row takes the colour of its own form; the bar shows category, missing inputs and reminders
  from `result`; the order name follows the form.
- [ ] **8, evaluation.** The scorer reads a pack, compares an answer with its expected values field by field, and
  counts category errors; run on the fake LLM only.
