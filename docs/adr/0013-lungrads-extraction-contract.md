# 13. The Lung-RADS LLM answer and where its prompt lives

Date: 2026-12-09

## Status

Accepted (project owner, 2026-12-09, decisions 1, 8 and 9 of the Lung-RADS form review). Applies
to every form read by ASR + LLM only; Lung-RADS (`lungrads-2022`) is the first.

## Context

Lung-RADS reports are read by ASR + LLM only (ADR 0011 §6, ADR 0012 §2): no dictation grammar,
no regex and no rule extraction. The TI-RADS answer (`TiradsExtraction`, schema 1.2) has a
fixed shape per thyroid field. It cannot hold the ~75 Lung-RADS fields, and it carries no
quote, so a value cannot be shown with the words it came from. The form pack
(`data/forms/lungrads-2022/`) already holds the fields, values, spoken phrases (`say`) and
inference hints.

## Decision

1. **Answer shape** (`LungExtraction`, JSON schema `voice2tirads/lungrads_extraction/0.1`):

   ```json
   {"schema_version": "0.1",
    "fields": {"<exam path>": {"value": ..., "quote": "..."}},
    "nodules": [{"quote": "...", "fields": {"<nodule key>": {"value": ..., "quote": "..."}}}]}
   ```

   Exam paths are the ontology keys (`exam.comparison`). Nodule keys drop the `nodule.`
   prefix (`attenuation`). A field not said is left out. `value` is typed by the field kind:
   choice, list of choices, boolean, number, `{long_mm, short_mm}` or text.
2. **The prompt lives in the pack.** `prompts/extraction/<version>/system.template.md` and
   `few_shots.jsonl` (synthetic cases only) are filled from the pack ontology by
   `backend/app/forms/extraction.py`. The ontology provides one line per field (key, label,
   spoken phrases → value, notes) and the inference hints. The request version is
   `<form>-onto<ontology version>-<prompt version>-<hash>`.
3. **Reading the answer** (`backend/app/domain/lungrads/extraction.py`):
   - Every value becomes a suggestion with `evidence.source = "slm"` and the LLM's quote. Its
     segment is the transcript line that contains the quote, compared as dictated and with
     spoken numbers as digits.
   - A key or value the form does not accept is dropped.
   - A nodule is anchored to the segment containing its quote (`seg:<id>`, or
     `seg:<id>:<n>:<hash>` when the line has several nodules). If its quote is in no segment,
     the anchor is `slm:<transcript hash>:<index>`.
4. **Inferences I01–I03 are hints in the prompt.** The app never applies them to the
   transcript. A value the LLM infers is a suggestion like any other.
5. **Same model and runner.** `SlmRunner` keeps one request and answer model per form. The
   queue, model, retry and staleness rules are shared with TI-RADS. A Lung answer is stored as
   `SlmRecord.lungrads_extraction`.

## Consequences

- When the LLM is off, failed, or still reading, a Lung-RADS draft has no values. The physician
  fills the fields by hand, and every value they set is kept.
- A re-read that quotes a nodule from another line gives it a new anchor. The physician's values
  on the old anchor then become orphaned: they are kept and shown as a reminder, never moved.
- The prompt is about 12,000 characters (75 fields). Long reports may need the prompt split by
  section. This must be measured on real dictation before the pack leaves `draft`.
- A new pack read by the LLM needs only its own template, few-shot cases and answer model. The
  runner and the case service stay unchanged.
