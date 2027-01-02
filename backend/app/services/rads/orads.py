"""O-RADS: the pack ``orads-us-2022`` with its decision table (ADR 0017)."""

from collections.abc import Mapping
from pathlib import Path
from typing import ClassVar

from app.domain.orads.assess import assess
from app.domain.orads.lesion import Limits
from app.messages.orads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult
from app.services.rads.pack_system import PackSystem, ScoreInput


class ORadsSystem(PackSystem):
    """``RadsSystem`` for pelvic ultrasound."""

    name = "O-RADS"
    notice_texts: ClassVar[Mapping[str, str]] = NOTICE_TEXTS

    def __init__(self, forms_dir: str | Path, form_id: str) -> None:
        """Read the pack, its limits and the management that depends on the lesion."""
        super().__init__(forms_dir, form_id)
        self._limits = Limits.of_pack(self.raw)
        rows = self.raw["assessment"]["management_rows"]
        self._management = {str(row["id"]): str(row["text"]) for row in rows}

    def score(self, case: ScoreInput) -> tuple[dict[int, LesionResult], ExamResult]:
        """The table of v2022 on the effective values; age only where the standard allows it."""
        version = self.ontology.standard.rules_version
        return assess(case.values, case.ids, version, self._limits, self._management, case.age)
