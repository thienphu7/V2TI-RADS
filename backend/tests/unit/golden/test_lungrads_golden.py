"""The Lung-RADS pipeline gives the same results and the same report as the golden snapshot.

A difference means a user-visible change of Lung-RADS (LLM request, category, reminder, printed
text). Refactoring must not cause one. For an intended change, review every listed difference,
then rewrite the fixture with ``backend/tests/golden/make_lungrads_golden.py --write`` and say why
in the pull request.
"""

from tests.golden import make_lungrads_golden as lung
from tests.golden import make_tirads_golden as tirads


def test_lung_cases_match_the_golden_snapshot() -> None:
    diffs = tirads.diff_golden(tirads.read_fixture(lung.FIXTURE_PATH), lung.build_golden())

    assert not diffs, "\n".join(diffs[:60])
