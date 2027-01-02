"""LI-RADS: the pack ``lirads-ctmr-2018`` with its algorithm (ADR 0017)."""

from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from app.domain.lirads.assess import Rules, assess
from app.messages.lirads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult
from app.services.rads.pack_system import PackSystem, ScoreInput


class LiRadsSystem(PackSystem):
    """``RadsSystem`` for CT and MRI of the liver."""

    name = "LI-RADS"
    notice_texts: ClassVar[Mapping[str, str]] = NOTICE_TEXTS

    def __init__(self, forms_dir: str | Path, form_id: str) -> None:
        """Read the pack, its limits and the order of concern."""
        super().__init__(forms_dir, form_id)
        self._rules = Rules.of_pack(self.raw)

    def rank(self, code: str) -> int:
        """Concern, not print order: LR-5 comes before LR-M in the case list."""
        return self._rules.concern.get(code, -1)

    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """The algorithm of v2018 on the effective values."""
        return assess(case.values, case.ids, case.exam_date, self._rules, case.age)
