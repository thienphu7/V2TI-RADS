"""ACR Lung-RADS v2022 scoring engine: deterministic, pure Python, no I/O.

This is the scoring step of ADR 0011 (sections 5 and 6): Lung-RADS runs on ASR + LLM with no
rule extraction from the transcript. The LLM fills the structured input (`ExamInput` with its
`NoduleInput`s); this package only computes the category, the recommendation and the derived
values from it, and never reads the transcript or dictated words. The LLM step, prompt, API and
UI are on hold (ADR 0011 §6).
"""
