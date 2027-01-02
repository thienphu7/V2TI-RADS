"""The RADS systems by form id: the only place that maps a form to its implementation.

To add a system, write its module next to this one and add one line to ``FACTORIES``.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.rules import TiradsRules
from app.forms import LUNGRADS_2026_FORM_ID, LUNGRADS_FORM_ID, TIRADS_FORM_ID
from app.schemas.templates import ReportTemplate
from app.services.interfaces import Extractor
from app.services.rads.base import RadsSystem
from app.services.rads.birads import BiRadsSystem
from app.services.rads.lirads import LiRadsSystem
from app.services.rads.lungrads import LungRadsSystem
from app.services.rads.orads import ORadsSystem
from app.services.rads.pirads import PiRadsSystem
from app.services.rads.tirads import TiradsSystem


@dataclass(frozen=True)
class RadsContext:
    """What the systems are built from: the packs folder and this deployment's settings."""

    forms_root: Path
    tirads_rules: TiradsRules
    tirads_prompt_version: str = "v2"
    tirads_templates: Mapping[str, ReportTemplate] = field(default_factory=dict)
    tirads_extractor: Extractor | None = None  # None: the TI-RADS rules
    slm_sole_source: bool = True


def _tirads(c: RadsContext) -> TiradsSystem:
    return TiradsSystem(
        rules=c.tirads_rules,
        prompt_version=c.tirads_prompt_version,
        templates=c.tirads_templates,
        extractor=c.tirads_extractor or extract,
        slm_sole_source=c.slm_sole_source,
    )


FACTORIES: dict[str, Callable[[RadsContext], RadsSystem]] = {
    TIRADS_FORM_ID: _tirads,
    LUNGRADS_FORM_ID: lambda c: LungRadsSystem.load(c.forms_root),
    LUNGRADS_2026_FORM_ID: lambda c: LungRadsSystem.load(c.forms_root, LUNGRADS_2026_FORM_ID),
    "birads-mg-2025": lambda c: BiRadsSystem(c.forms_root, "birads-mg-2025"),
    "birads-us-2025": lambda c: BiRadsSystem(c.forms_root, "birads-us-2025"),
    "lirads-ctmr-2018": lambda c: LiRadsSystem(c.forms_root, "lirads-ctmr-2018"),
    "orads-us-2022": lambda c: ORadsSystem(c.forms_root, "orads-us-2022"),
    "pirads-2-1": lambda c: PiRadsSystem(c.forms_root, "pirads-2-1"),
}
# active whatever V2R_FORMS lists: reports saved before forms existed are TI-RADS ones
_ALWAYS_ACTIVE = (TIRADS_FORM_ID,)


class RadsRegistry:
    """The systems of one running app."""

    def __init__(self, context: RadsContext, enabled: Sequence[str]) -> None:
        """Build the systems of the enabled forms now, so an invalid pack stops the start.

        An enabled form without an implementation is skipped: the API reports it as not ready.
        """
        self._context = context
        self._systems: dict[str, RadsSystem] = {}
        ids = dict.fromkeys((*_ALWAYS_ACTIVE, *enabled))
        self._active = [s for s in map(self.get, ids) if s is not None]
        # a form with a pack but no implementation: the TI-RADS fields, filled in by hand
        self._unread = _tirads(context).without_reading()

    def __contains__(self, form_id: str) -> bool:
        """Whether the form has an implementation, enabled or not."""
        return form_id in FACTORIES

    def get(self, form_id: str) -> RadsSystem | None:
        """The system of a form, even one no longer offered (its old reports stay readable)."""
        if form_id not in self._systems:
            factory = FACTORIES.get(form_id)
            if factory is None:
                return None
            self._systems[form_id] = factory(self._context)
        return self._systems[form_id]

    def of_report(self, form_id: str) -> RadsSystem:
        """The system a report is shown with.

        A form without one shows the TI-RADS fields; no rule reads its dictation.
        """
        return self.get(form_id) or self._unread

    def active(self) -> list[RadsSystem]:
        """The systems in use here: TI-RADS, then the other enabled forms."""
        return list(self._active)
