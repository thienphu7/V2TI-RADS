# 7. Department dictation conventions that differ from ACR TI-RADS wording

Date: 2026-11-12

## Status

Accepted (provisional). Extends ADR 0005; the product serves one department today.

## Context

A survey of the department's physicians (November 2026) gave three conventions for reading
dictation that differ from the ACR TI-RADS 2017 lexicon or from how the app read it:

1. The isthmus is reported by its measurement only. The grade "bình thường / dày / mỏng"
   (normal / thickened / thin) is not used.
2. "Xâm lấn ngoài tuyến giáp" (extra-thyroidal extension) and "có xâm lấn phá vỡ vỏ bao"
   (invasion breaking the capsule) mean the same thing.
3. "Không kèm đuôi sao chổi lớn" (no large comet-tail artifact) means "không vi vôi hóa"
   (no microcalcification).

## Decision

1. `gland.isthmus_thickness` is removed from the ontology, the extraction schema (now 1.2), the
   UI and the report; only `gland.isthmus_thickness_mm` remains ("Bề dày eo tuyến ~ N mm").
   "Eo tuyến bình thường" with no number still places the next nodule at the isthmus but
   records no value. SLM answers stored under schema 1.1 are upgraded on read by dropping the
   grade. An undictated isthmus gets no default sentence: the default phrase "Bề dày eo tuyến
   bình thường" is removed, and the isthmus line reads only its parenchyma and nodules.
2. Both phrasings give the margin `extrathyroidal_extension` (3 points, as in ACR), labelled
   "Xâm lấn ngoài tuyến giáp (phá vỡ vỏ bao)". Since the capsule is broken, such a nodule also
   counts as against the capsule (`subcapsular`) for the department FNA rule F02 (ADR 0005).
   That part follows `V2T_DEPARTMENT_RULES`; with the rules off, nothing changes for ACR.
3. "Không (kèm / có) đuôi sao chổi (lớn)" said on its own gives echogenic foci `none`. When
   the same nodule already has a described focus, typically "nốt tăng âm lấm tấm không kèm đuôi
   sao chổi" (ACR punctate echogenic foci, 3 points), the phrase only qualifies that focus and
   adds nothing; a focus described after it replaces the `none` it implied. This keeps the
   three points of punctate foci and avoids the blocking error "không vôi hóa" + a focus.

Conventions 1 and 3 change how dictation is read, so they apply whatever the value of
`V2T_DEPARTMENT_RULES`.

## Consequences

- On the 180 synthetic cases the rule extractor gives identical results before and after: no
  case grades the isthmus without a number, every comet-tail phrase follows "nốt tăng âm lấm
  tấm", and no case has extra-thyroidal extension.
- The SLM prompt and schema change (prompt hash and schema 1.2); the benchmark gold drops the
  always-null `isthmus_thickness` key. Earlier SLM benchmark numbers were measured on schema 1.1.
- Convention 3 was confirmed for the phrase on its own. Whether "nốt tăng âm không kèm đuôi sao
  chổi lớn" (a focus without saying "lấm tấm") should be punctate foci, as the app reads it now,
  is still to be confirmed with the physicians.
- Review these conventions with physicians from any other department before it uses the
  product, as for ADR 0005.
