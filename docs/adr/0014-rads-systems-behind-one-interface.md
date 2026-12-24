# 14. RADS systems sit behind one interface and one registry

Date: 2026-12-24

## Status

Accepted (project owner, 2026-12-22, as the restructuring plan). Carries out
[ADR 0012](0012-rads-form-packs-llm-only.md) in the code and does not replace it: form packs,
LLM-only reading of new systems and rule tables without a generic engine stay as decided there.
Changes CONVENTIONS §2.

## Context

ADR 0012 gave each system a folder of data. The code did not follow: shared services, schemas and
screens asked "is this Lung-RADS?" in many places, TI-RADS code sat in folders with general names
(`domain/dictation`, `domain/findings`, `domain/report`), and the TI-RADS ontology, prompt and
templates were outside its pack. A third system would have meant editing all of these.

## Decision

1. **One interface.** `RadsSystem` in `services/rads/base.py` holds what TI-RADS and Lung-RADS both
   need, and nothing else. It is extended when a real system needs more, not before.
2. **One registry.** `services/rads/registry.py` is the only place in the backend that maps a
   `form_id` to an implementation; `ui/src/rads/` is its counterpart in the UI.
3. **Code by owner.** `domain/<system>/` belongs to one system, `domain/common/` to what two or more
   use. Systems do not import each other.
4. **TI-RADS is a pack like the others**, in `data/forms/tirads-acr-2017/`. This ends the
   step-by-step move of ADR 0012, decision 1. Its ontology keeps `patterns`, because TI-RADS keeps
   its rules.
5. **Saved data does not move.** Form ids, the `v1` API and the keys in stored reports keep their
   names, also where they name a system. New systems store their answer and result under neutral keys.
6. **Tests hold the structure.** A contract test runs every registered system through a case; a
   made-up system is registered in the tests only. A boundary test fails on a forbidden import or a
   system named in shared code; its exceptions are listed with their reasons.

Not chosen: plug-ins found at run time, a rule engine driven by YAML, one service per system. With a
few systems written by one team, a line in a dictionary does the same with less to understand.

## Consequences

- A new system adds folders and one line in the backend registry, plus its entries in the UI and in
  the tests ([guide](../adding-a-rads-system.md)).
- The `v1` API still has fields named after TI-RADS and Lung-RADS. The result of a new system reaches
  the case list, but not yet the case view; that needs an optional field.
- Speech recognition words and voice profiles are still the thyroid ones for every form. They are
  exceptions in the boundary test, not part of the interface.
- Reports made before this change read the same; there is no migration.
