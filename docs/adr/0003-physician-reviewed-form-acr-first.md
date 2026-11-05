# 3. Physician-reviewed reporting form, ACR TI-RADS first

Date: 2026-11-05

## Status

Accepted

## Context

The team collected physician feedback on the reporting form (handoff package "tirads-handoff_v2",
review sheet dated 2026-11-04). The package repeated the same facts in several files (a JSON
Schema, a rules JSON, a README, a sentence template and a test-case CSV) and contained values
that differ from ACR TI-RADS 2017, partly because of errors when the feedback was transcribed.

## Decision

1. **ACR TI-RADS 2017 wins** over the handoff whenever they disagree. Not adopted:
   mixed cystic-solid "mostly solid" = 2 points (ACR: 1), TR5 "always FNA" (ACR: FNA >= 10 mm,
   follow-up >= 5 mm), TR4 next to the capsule or isthmus "always FNA" (ACR: size only).
2. **Only what changes behaviour is taken, each fact in one place:**

   | Fact | Single home |
   | --- | --- |
   | Points, levels, thresholds, undescribed-category defaults | `data/schemas/tirads_rules.json` |
   | Field choices and their Vietnamese labels | `backend/app/messages/vi.py` (`OPTION_LABELS`) |
   | Dictation wording -> value | `backend/app/domain/dictation/lexicon.py` |
   | Report sentences | `backend/app/domain/report/render.py` |
   | Checks shown to the physician | `backend/app/domain/tirads/validation.py` + `MSG` |
   | Expected results of the handoff cases | `backend/tests/unit/domain/test_acr_cases.py` |

   Adopted from the form: nodule position "rải rác" and the position check; "giới hạn" kept apart
   from the margin; one parenchyma choice (đồng nhất / giảm âm không đồng nhất / không đồng nhất);
   Doppler normal / increased / markedly increased; isthmus thickness grade; non-mass lesions
   (described, never scored); lymph-node impression with node FNA for "cần phân biệt" or
   "nghi bệnh lý"; rule N01 ("nhân giảm âm" without a composition is read as solid, flagged);
   ACR "cannot be determined" values for undescribed mostly-cystic mixed nodules; total of
   1 point placed in TR2 with a reminder (ACR leaves it undefined); identical nodules written as
   one sentence; conclusion lines per name and level, highest level first; department wording
   for the recommendation.

   Not taken: the handoff JSON Schema and its nesting of nodules inside lobes (findings stay a
   flat path map grouped at render time), E/W code names, the README and the editor workspace
   file. The capsule / isthmus relation stays free text because no ACR rule depends on it.

## Consequences

(The fact table above is superseded by ADR 0004: the knowledge now lives in
`data/ontology/tirads.yaml`.)

Changing a value means editing one file above. The extraction contract
(`data/schemas/tirads_extraction.schema.json`, now 1.1) is shared with the LLM benchmark in
`eval/llm/`; `backend/tests/unit/test_extraction_contract.py` fails when one of its enums no
longer equals the app's choice list, and the benchmark gold is rebuilt with
`eval/llm/build_dataset.py`. Per-lobe parenchyma and Doppler, dictated
volumes (ml) and a structured per-nodule comparison are not implemented yet.
