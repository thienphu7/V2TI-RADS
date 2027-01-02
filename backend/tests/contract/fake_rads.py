"""A made-up RADS system: all that a new system has to write.

It exists to prove that a system can be added without editing shared code: the contract tests
register it in ``registry.FACTORIES`` and drive it through the same API as the real ones. Its
rule (a high-risk nodule is category 2, anything else 1) means nothing medically.
"""

from collections.abc import Mapping
from typing import ClassVar

from app.schemas.rads_result import ExamResult, LesionResult
from app.services.rads.pack_system import PackSystem, ScoreInput

FAKE_FORM_ID = "fake-rads-1"


class FakeSystem(PackSystem):
    """``RadsSystem`` for the made-up form."""

    name = "FAKE-RADS"
    notice_texts: ClassVar[Mapping[str, str]] = {"OLD": "Older than 90."}

    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """Category 2 for a high risk."""
        high = [case.values[f"nodules.{nid}.risk"] == "high" for nid in case.ids]
        lesions = {
            nid: LesionResult(category="2" if h else "1", complete=True)
            for nid, h in zip(case.ids, high, strict=True)
        }
        return lesions, ExamResult(
            computed_category="2" if any(high) else "1",
            complete=True,
            notices=["OLD"] if (case.age or 0) > 90 else [],
            rules_version=self.ontology.standard.rules_version,
        )
