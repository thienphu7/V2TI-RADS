"""Simulated cases read aloud by a physician stay free of critical errors.

The cases (eval/real/cases.jsonl.gpg) are public teaching scripts, not patients.
A change to the lexicon, the extractor or the rules + SLM merge that breaks a reading the app
already got right fails here; ``eval/real/check.py`` prints the full comparison.
"""

import importlib.util
from pathlib import Path

import pytest

CHECK = Path("eval/real/check.py")


def _check():
    spec = importlib.util.spec_from_file_location("real_check", CHECK)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


check = _check()


# encrypted cases: without the key (a fresh clone, CI) the test is skipped, never failed
CASES = check.load_cases()


@pytest.mark.skipif(not CASES, reason="no key for eval/real/cases.jsonl.gpg")
@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_real_reading_has_no_critical_error(case: dict) -> None:
    for layer, policy, fields, crit in check.run(case):
        if policy == "llm":
            continue  # the model alone is not what the app shows
        assert crit == [], (layer, policy, crit)
        ok, total = fields["e2e_tr"]
        assert ok == total, (layer, policy, "computed TI-RADS")
