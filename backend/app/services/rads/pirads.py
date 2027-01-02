"""PI-RADS: the pack ``pirads-2-1`` with its decision table (ADR 0017)."""

from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from app.domain.pirads.assess import assess
from app.messages.pirads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult
from app.services.rads.pack_system import PackSystem, ScoreInput


class PiRadsSystem(PackSystem):
    """``RadsSystem`` for prostate MRI."""

    name = "PI-RADS"
    notice_texts: ClassVar[Mapping[str, str]] = NOTICE_TEXTS

    def __init__(self, forms_dir: str | Path, form_id: str) -> None:
        """Read the pack and the factor of the prostate volume."""
        super().__init__(forms_dir, form_id)
        self._volume_factor = float(self.raw["thresholds"]["volume_factor"])

    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """The tables of v2.1 on the effective values."""
        version = self.ontology.standard.rules_version
        return assess(case.values, case.ids, version, self._volume_factor)
