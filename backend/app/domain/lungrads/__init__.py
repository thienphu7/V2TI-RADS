"""ACR Lung-RADS v2022 scoring engine: deterministic, pure Python, no I/O.

This is the scoring step of ADR 0011 (sections 5 and 6): Lung-RADS runs on ASR + LLM with no
rule extraction from the transcript. The LLM fills the structured input (`ExamInput` with its
`NoduleInput`s); this package only computes the category, the recommendation and the derived
values from it, and never reads the transcript or dictated words.

ADR 0012 (sections 3 and 4): the Lung-RADS form pack ontology
(`data/forms/lungrads-2022/ontology.yaml`) is the source of the field names, value names and
rule ids used here, and of the numbers: `rules.rules_from_ontology` builds the thresholds from
the parsed ontology (the caller reads the file) and a unit test keeps the default rule set equal
to it. Another unit test checks every row of the ontology's `assessment` block against the
engine. Engine rules the ontology has no row for yet are P1-P5, awaiting physician review.
"""
