"""LI-RADS CT/MRI v2018: the category of each observation, by code alone.

Pure Python, no I/O; nothing here reads the transcript (ADR 0012). What needs a radiologist's
judgement (benign, tumour in vein) is an input, never inferred. The rule ids are those of the pack
(``data/forms/lirads-ctmr-2018/ontology.yaml``), which cites the page of each; a unit test holds
this package and the pack's rows against each other.
"""
