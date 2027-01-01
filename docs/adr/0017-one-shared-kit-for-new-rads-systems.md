# 17. New RADS systems are built on one shared kit, without waiting for a hospital template

Date: 2027-01-01

## Status

Accepted (project owner, 2027-01-01). Amends [ADR 0012](0012-rads-form-packs-llm-only.md): PI-RADS is no longer
on hold until the department supplies a report template. Adds to
[ADR 0014](0014-rads-systems-behind-one-interface.md).

## Context

PI-RADS, O-RADS, LI-RADS and BI-RADS are listed in the app and have no code. They were waiting for the hospital's
report templates. Lung-RADS shows what a system costs when it writes everything itself: about 5,700 lines in its
domain package, 1,300 of them the report. Four more like it would be four places to fix each safety fault.

## Decision

1. **Build now, from the current ACR publication, with a standard template.** Wording, order, normal sentences
   and templates are data in the form pack. A hospital template that arrives later is an edit of that data.
2. **What does not depend on the medicine is written once** in `domain/common` and `services/rads`: reading the
   LLM's answer, leaving out a denied finding, the report, the template editor. A system adds its pack and, when
   its standard defines one, a decision table in Python (ADR 0012 §3 stands: no rule engine driven by YAML).
3. **Everything stays a draft** until a physician has read it: pack version `-draft`, offered by no default.
4. **No category the standard does not define.** BI-RADS has no decision table, so the app computes none.
5. **Lung-RADS and TI-RADS keep their own reports.** They share the answer reading and the denial check only;
   their golden reports are fixed.

## Consequences

- A layout the kit cannot print is a change of the kit, for every system. The kit gets no option that only one
  system uses; such a system overrides the method instead.
- Packs hold our own wording and cite the ACR page. ACR text, images and PDFs are not committed: they are all
  rights reserved and the repository is public.
- The full design is in
  [2027-01-01-rads-expansion-design.md](../superpowers/specs/2027-01-01-rads-expansion-design.md).
