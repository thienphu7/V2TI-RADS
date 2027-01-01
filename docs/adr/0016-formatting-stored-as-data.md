# 16. Report formatting is stored as data, beside the plain text

Date: 2027-01-01

## Status

Accepted (project owner, 2027-01-01, as the plan for basic editing tools). Adds to
[ADR 0014](0014-rads-systems-behind-one-interface.md); the same for every RADS system.

## Context

A physician rewrites a section in a plain text box. Basic formatting was asked for: bold, italic, underline,
bullet and numbered lists, indent. Hand-edited sections are plain strings in `section_edits`, which saved
cases, older clients and the patient history read. A signed report must print as it was signed.

## Decision

1. **Data, not HTML.** A section is a list of lines. A line has spans, an optional `list_kind`
   (`bullet`, `number`) and an `indent` (0–4); a span has text and `marks` (`bold`, `italic`, `underline`).
   Anything else is refused. No markup is stored, so none has to be cleaned or can run in the browser.
2. **The plain text stays what counts.** `section_edits` keeps its type and meaning. The formatting is in
   `section_formats` beside it. The server makes the text from the formatted lines, never the reverse, and
   uses formatting only while it still gives exactly that text.
3. **Numbers are counted once, by the server.** A printed line carries its `marker` ("•", "2."). Screen,
   print and plain text show that one.
4. **Nothing new without formatting.** Every new key is optional and left out when empty: a case without
   formatting is stored and returned as before, and there is no migration.
5. **Text alone drops the formatting.** A client that does not know `lines` replaces the whole section, as
   it always did.

Not chosen: HTML (must be sanitised on every path, and ties saved reports to an editor), Markdown (no
underline; characters a physician types would become formatting), the editor's own JSON (ties saved reports
to one library).

## Consequences

- Going back to a version without formatting keeps every word, list numbers included; only the look is lost.
- A formatted section is a hand-edited one: it stops following the dictation, as before.
- Templates use the same lines beside their plain text (technique line, free-text blocks) and marks on block
  headings. This is the look of generated text, so a section printed from such a template stays automatic.
- Fonts, sizes, colours, tables and images need a new decision, not a new mark.
