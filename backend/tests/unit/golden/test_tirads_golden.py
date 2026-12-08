"""The SLM request, the generated schemas and the printed reports of the eval cases do not change.

Golden regression net for refactors that must not change behaviour (first: moving the TI-RADS
ontology, prompts and templates into a "form pack" under ``data/forms/<form_id>/``). The
snapshot is rebuilt with the SLM off, deterministically, by
``tests/golden/make_tirads_golden.py`` and compared with
``tests/fixtures/golden/tirads_golden.jsonl``; see that module for what is covered.

A failure lists every differing case id and field (``SYN-014: rules.final.sha.section:conclusion:
'…' -> '…'``). Before regenerating, decide whether the change is intended:

* a refactor that must be byte-identical: the failure is a regression, fix the code;
* an intended change (ontology, prompt, few-shot, rules, template or wording, approved by the
  owner with its eval table): inspect a case with
  ``.venv\\Scripts\\python.exe backend/tests/golden/make_tirads_golden.py --show SYN-014``
  (run it on the old and the new code to diff the printed text), then rewrite the fixture with
  ``.venv\\Scripts\\python.exe backend/tests/golden/make_tirads_golden.py --write``
  and commit it together with the change, saying in the PR which fields changed and why.

When a refactor moves or renames what the generator imports (the ontology loaders, the schema
builders, the templates directory), adapt ``make_tirads_golden.py`` only; the fixture must stay
untouched for the refactor to pass.
"""

from typing import Any

from tests.golden import make_tirads_golden as golden

MAX_LISTED = 60


def test_eval_cases_match_the_golden_snapshot() -> None:
    expected = golden.read_fixture()

    actual = golden.build_golden()

    diffs = golden.diff_golden(expected, actual)
    shown = "\n".join(diffs[:MAX_LISTED])
    more = f"\n... and {len(diffs) - MAX_LISTED} more" if len(diffs) > MAX_LISTED else ""
    cases = sorted({d.split(":", 1)[0] for d in diffs})
    assert not diffs, (
        f"golden snapshot differs in {len(cases)} record(s): {', '.join(cases)}\n"
        f"{shown}{more}\n"
        "Intended change? See this test's docstring before running "
        "backend/tests/golden/make_tirads_golden.py --write"
    )


def test_fixture_covers_the_whole_test_split() -> None:
    fixture = golden.read_fixture()
    cases = golden.load_test_cases()

    assert fixture[0]["kind"] == "shared"
    assert [r["id"] for r in fixture[1:]] == [c["id"] for c in cases]
    assert len(cases) > 150  # the test split, not a smoke subset


def test_diff_names_the_case_and_the_field() -> None:
    expected: list[dict[str, Any]] = [
        {"kind": "shared", "request": {"version": "a"}},
        {"kind": "case", "id": "SYN-1", "rules": {"final": {"sha": {"section:x": "1"}}}},
    ]
    actual: list[dict[str, Any]] = [
        {"kind": "shared", "request": {"version": "b"}},
        {"kind": "case", "id": "SYN-1", "rules": {"final": {"sha": {"section:x": "2"}}}},
        {"kind": "case", "id": "SYN-2"},
    ]

    diffs = golden.diff_golden(expected, actual)

    assert diffs == [
        "<shared>: request.version: 'a' -> 'b'",
        "SYN-1: rules.final.sha.section:x: '1' -> '2'",
        "SYN-2: not in the fixture",
    ]
