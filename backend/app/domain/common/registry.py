"""Field registries: which field paths a form has and what values each accepts.

TI-RADS builds its registry from ``data/ontology/tirads.yaml`` in ``fields.py`` (the default
everywhere). A form pack builds its own from the pack ontology (``registry_from_pack``): fields
``nodule.<key>`` are per lesion and used as ``nodules.<id>.<key>``; every other field is one
per report under its own key.
"""

from dataclasses import dataclass, field

from app.forms.ontology import PackOntology
from app.forms.tirads import FieldKind
from app.messages.vi import OPTION_LABELS

LESION_PREFIX = "nodule."
# axes of a Lung-RADS `dims` field (ACR note 4: long and short axis)
LONG_SHORT_AXES = ("long_mm", "short_mm")


@dataclass(frozen=True)
class FieldSpec:
    """Shape of one field; kind, ACR category and options come from the ontology."""

    key: str
    kind: FieldKind
    acr_category: str | None = None
    # allowed values of a pack field; None = the TI-RADS ontology's option labels
    values: tuple[str, ...] | None = None

    @property
    def options(self) -> tuple[str, ...]:
        """Allowed values for choice fields."""
        if self.values is not None:
            return self.values
        return tuple(OPTION_LABELS.get(self.key, {}))


@dataclass(frozen=True)
class NumberRange:
    """Values a physician may set on a number field (or an axis of a dims field)."""

    low: float
    high: float
    low_included: bool = False

    def contains(self, value: float) -> bool:
        """Whether ``value`` is inside the range (the upper bound is always excluded)."""
        above = value >= self.low if self.low_included else value > self.low
        return above and value < self.high


@dataclass(frozen=True)
class FieldRegistry:
    """The fields of one form.

    Attributes:
        form_id: The form these fields belong to.
        report: Concrete path -> spec of the fields that occur once per report.
        lesion: Key -> spec of the fields of each lesion (``nodules.<id>.<key>``).
        dim_keys: Axes a ``dims`` value may carry.
        numbers: Allowed range of numbers and dims axes.
    """

    form_id: str
    report: dict[str, FieldSpec]
    lesion: dict[str, FieldSpec]
    dim_keys: tuple[str, ...]
    numbers: NumberRange = field(default_factory=lambda: NumberRange(0, 1000))


def _pack_spec(onto: PackOntology, key: str) -> FieldSpec:
    spec = onto.field(key)
    values = tuple(onto.values_of(key)) if spec.kind in (FieldKind.CHOICE, FieldKind.MULTI) else ()
    return FieldSpec(key, spec.kind, None, values)


def registry_from_pack(onto: PackOntology, form_id: str) -> FieldRegistry:
    """The registry of a form pack, in the ontology's field order.

    Numbers may be 0 (pack-years, years since quitting) and as large as a nodule volume in mm³;
    the scoring adapter ignores values its table cannot use.
    """
    report: dict[str, FieldSpec] = {}
    lesion: dict[str, FieldSpec] = {}
    for key in onto.fields:
        if key.startswith(LESION_PREFIX):
            lesion[key.removeprefix(LESION_PREFIX)] = _pack_spec(onto, key)
        else:
            report[key] = _pack_spec(onto, key)
    return FieldRegistry(
        form_id=form_id,
        report=report,
        lesion=lesion,
        dim_keys=LONG_SHORT_AXES,
        numbers=NumberRange(0, 100_000, low_included=True),
    )
