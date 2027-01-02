"""BI-RADS: the ultrasound and mammography packs of v2025 (ADR 0017). Nothing is computed."""

from collections.abc import Mapping
from typing import ClassVar

from app.domain.birads.checks import assess
from app.messages.birads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult
from app.services.rads.pack_system import PackSystem, ScoreInput

MAMMOGRAPHY = "MG"  # the modality whose summary form divides category 4


class BiRadsSystem(PackSystem):
    """``RadsSystem`` for the breast, one instance per form."""

    name = "BI-RADS"
    notice_texts: ClassVar[Mapping[str, str]] = NOTICE_TEXTS

    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """No category: what is missing and what does not fit."""
        standard = self.ontology.standard
        letters = self.raw["standard"]["modality"] == MAMMOGRAPHY
        return assess(case.values, case.ids, standard.rules_version, letters=letters)
