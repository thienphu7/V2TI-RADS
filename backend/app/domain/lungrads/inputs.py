"""Effective field values of a Lung-RADS report -> the engine's ``ExamInput``.

The fields are the physician's values and the LLM's suggestions merged (ontology paths,
``nodules.<id>.<key>`` per nodule); nothing here reads the transcript (ADR 0012 §2). A value the
table cannot use (an unknown value name, a size of 0, a value marked "not determinable") is left
out, so the engine reports the field as missing instead of failing. The exam date comes from the
order and the age from the patient's birth date. One airway nodule and one cyst are read per
exam (owner decision 6, 2026-12-09).
"""

from collections.abc import Mapping, Sequence
from datetime import date
from enum import StrEnum
from typing import TypeGuard, TypeVar

from app.domain.common.dates import parse_date
from app.domain.lungrads.dates import follow_up_kind
from app.domain.lungrads.models import (
    AirwayNodule,
    Attenuation,
    BonesStatus,
    Calcification,
    CalcificationPattern,
    Category,
    Comparison,
    Consolidation,
    CoronaryCalcification,
    CystChange,
    CystComponent,
    CystType,
    Dims,
    Evolution,
    ExamInput,
    Fat,
    FollowUpType,
    FullyEvaluable,
    Juxtapleural,
    Lesion,
    LymphNodes,
    Margin,
    NoduleCount,
    NoduleInput,
    OtherLungFinding,
    Shape2D,
    SmokingStatus,
    SuspiciousFeature,
)
from app.schemas.findings import FieldState, FieldValue

AIRWAY_ID = "airway"
CYST_ID = "cyst"
_E = TypeVar("_E", bound=StrEnum)
# A mass outside the lungs, by its field and value: it suggests S (proposal P6).
_MASSES = (
    ("breast.status", "mass"),
    ("adrenal.status", "mass"),
    ("soft_tissue.status", "mass"),
    ("pleura.findings", "mass"),
)


class _Values:
    """Typed reads of effective values; anything unusable reads as None."""

    def __init__(self, fields: Mapping[str, FieldState]) -> None:
        self._fields = fields

    def raw(self, path: str) -> FieldValue:
        """The effective value at the path, or None when the field is absent."""
        st = self._fields.get(path)
        return st.value if st else None

    def choice(self, path: str, enum: type[_E]) -> _E | None:
        """The value as a member of the enum, or None when it is not one of its values."""
        v = self.raw(path)
        if not isinstance(v, str):
            return None
        try:
            return enum(v)
        except ValueError:
            return None

    def many(self, path: str, enum: type[_E]) -> tuple[_E, ...]:
        """The list value as enum members, unknown items dropped and duplicates removed."""
        v = self.raw(path)
        if not isinstance(v, list):
            return ()
        out = []
        for item in v:
            try:
                out.append(enum(item))
            except ValueError:
                continue
        return tuple(dict.fromkeys(out))

    def flag(self, path: str) -> bool | None:
        """The value when it is a boolean, else None."""
        v = self.raw(path)
        return v if isinstance(v, bool) else None

    def number(self, path: str, positive: bool = True) -> float | None:
        """The numeric value; None when negative, or zero while `positive` is set."""
        v = self.raw(path)
        if isinstance(v, bool) or not isinstance(v, int | float):
            return None
        if v < 0 or (positive and v == 0):
            return None
        return float(v)

    def dims(self, path: str) -> Dims | None:
        """The positive long/short axes, longest first, or None when no axis is usable."""
        v = self.raw(path)
        if not isinstance(v, dict):
            return None
        axes = sorted(
            (x for x in (v.get("long_mm"), v.get("short_mm")) if _positive(x)), reverse=True
        )
        if not axes:
            return None
        return Dims(long_mm=float(axes[0]), short_mm=float(axes[1]) if len(axes) > 1 else None)

    def text_date(self, path: str) -> date | None:
        """The string value read as a date (``dates.parse_date``), else None."""
        v = self.raw(path)
        return parse_date(v) if isinstance(v, str) else None


def _positive(value: float | None) -> TypeGuard[float]:
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def age_at(birth: date | None, on: date | None) -> int | None:
    """Age in whole years on a date; None without both dates."""
    if birth is None or on is None or on < birth:
        return None
    return on.year - birth.year - ((on.month, on.day) < (birth.month, birth.day))


def _nodule(v: _Values, nid: int) -> NoduleInput:
    p = f"nodules.{nid}."
    return NoduleInput(
        id=str(nid),
        lesion=Lesion.NODULE,
        attenuation=v.choice(p + "attenuation", Attenuation),
        size=v.dims(p + "size"),
        mean_diameter_mm=v.number(p + "mean_diameter_mm"),
        solid_component_mm=v.number(p + "solid_component_mm"),
        volume_mm3=v.number(p + "volume_mm3"),
        solid_component_volume_mm3=v.number(p + "solid_component_volume_mm3"),
        solid_component_evolution=v.choice(p + "solid_component_evolution", Evolution),
        shape_2d=v.choice(p + "shape_2d", Shape2D),
        margin=v.choice(p + "margin", Margin),
        fat=v.choice(p + "fat", Fat),
        calcification=v.choice(p + "calcification", Calcification),
        calcification_pattern=v.many(p + "calcification_pattern", CalcificationPattern),
        evolution=v.choice(p + "evolution", Evolution),
        prior_size=v.dims(p + "prior_size"),
        prior_category=v.choice(p + "prior_category", Category),
        prior_volume_mm3=v.number(p + "prior_volume_mm3"),
        prior_solid_component_mm=v.number(p + "prior_solid_component_mm"),
        prior_solid_component_volume_mm3=v.number(p + "prior_solid_component_volume_mm3"),
        juxtapleural=v.choice(p + "juxtapleural", Juxtapleural),
        cavitary=v.flag(p + "cavitary") is True,
        suspicious_features=v.many(p + "suspicious_features", SuspiciousFeature),
        proven_benign=v.flag(p + "proven_benign") is True,
        pleural_contact=v.flag(p + "pleural_contact"),
        pleural_tenting=v.flag(p + "pleural_tenting"),
        pet_ct_negative=v.flag(p + "pet_ct_negative") is True,
        resolved=v.flag(p + "resolved") is True,
        physician_category=v.choice(p + "physician_category", Category),
    )


def _airway_and_cyst(v: _Values) -> list[NoduleInput]:
    out = []
    airway = v.choice("airway.nodule", AirwayNodule)
    if airway is not None and airway is not AirwayNodule.NONE:
        out.append(
            NoduleInput(
                id=AIRWAY_ID,
                lesion=Lesion.AIRWAY,
                airway_nodule=airway,
                airway_evolution=v.choice("airway.evolution", Evolution),
                airway_contains_air=v.flag("airway.contains_air") is True,
            )
        )
    cyst = v.choice("cyst.type", CystType)
    change = v.choice("cyst.change", CystChange)
    component = v.choice("cyst.component", CystComponent)
    if (
        cyst is not None
        or change not in (None, CystChange.BASELINE)
        or component not in (None, CystComponent.NONE)
    ):
        out.append(
            NoduleInput(
                id=CYST_ID,
                lesion=Lesion.CYST,
                cyst_type=cyst,
                cyst_change=change,
                cyst_component=component,
                cyst_component_change=v.choice("cyst.component_change", Evolution),
            )
        )
    return out


def _masses(v: _Values) -> tuple[str, ...]:
    """Fields that name a mass in another organ."""
    found = []
    for path, wanted in _MASSES:
        value = v.raw(path)
        if value == wanted or (isinstance(value, list) and wanted in value):
            found.append(path)
    return tuple(found)


def _follow_up(
    v: _Values, exam_date: date | None, prior: date | None, nodules: Sequence[NoduleInput]
) -> tuple[FollowUpType | None, bool]:
    """The kind of exam, and whether it was derived: the dictated one, else from the dates."""
    dictated = v.choice("exam.follow_up_type", FollowUpType)
    if dictated is not None:
        return dictated, False
    if v.choice("exam.comparison", Comparison) is Comparison.NONE:
        return FollowUpType.BASELINE, True
    if exam_date is None or prior is None:
        return None, False
    prior_zero = v.flag("exam.prior_category_0")
    after_0 = (
        prior_zero
        if prior_zero is not None
        else any(n.prior_category is Category.C0 for n in nodules)
    )
    return follow_up_kind((exam_date - prior).days, after_0), True


def exam_input(
    fields: Mapping[str, FieldState],
    nodule_ids: Sequence[int],
    exam_date: date | None = None,
    birth_date: date | None = None,
) -> ExamInput:
    """The engine input of one report.

    Args:
        fields: Effective values by path (physician's, else suggested).
        nodule_ids: Current nodule ids, in report order.
        exam_date: Date of the exam (the order's date).
        birth_date: The patient's date of birth.

    Returns:
        The exam with one lesion per nodule, then the airway nodule and the cyst, if any.
    """
    v = _Values(fields)
    nodules = (*(_nodule(v, nid) for nid in nodule_ids), *_airway_and_cyst(v))
    prior = v.text_date("exam.comparison_date")
    if prior is not None and exam_date is not None and prior > exam_date:
        prior = None  # a prior exam cannot be later than this one; checks.py asks for the date
    follow_up_type, derived = _follow_up(v, exam_date, prior, nodules)
    return ExamInput(
        known_lung_cancer=v.flag("exam.known_lung_cancer") is True,
        age=age_at(birth_date, exam_date),
        age_50_80=v.flag("exam.age_50_80"),
        smoking_status=v.choice("exam.smoking_status", SmokingStatus),
        pack_years=v.number("exam.pack_years", positive=False),
        years_since_quit=v.number("exam.years_since_quit", positive=False),
        exam_date=exam_date,
        comparison=v.choice("exam.comparison", Comparison),
        comparison_date=prior,
        follow_up_type=follow_up_type,
        follow_up_type_derived=derived,
        lungs_fully_evaluable=v.choice("lungs.fully_evaluable", FullyEvaluable),
        lungs_nodule_count=v.choice("lungs.nodule_count", NoduleCount),
        lungs_other_findings=v.many("lungs.other_findings", OtherLungFinding),
        prior_category_0=v.flag("exam.prior_category_0"),
        lungs_consolidation=v.choice("lungs.consolidation", Consolidation),
        lungs_chronic_nodular_disease=v.flag("lungs.chronic_nodular_disease") is True,
        nodules=nodules,
        lymph_mediastinal_hilar=v.choice("lymph.mediastinal_hilar", LymphNodes),
        incidental_significant=v.flag("incidental.significant") is True,
        aorta_ascending_diameter_mm=v.number("aorta.ascending_diameter_mm"),
        pulmonary_artery_diameter_mm=v.number("pulmonary_artery.diameter_mm"),
        coronary_calcification=v.choice("coronary.calcification", CoronaryCalcification),
        bones_status=v.choice("bones.status", BonesStatus),
        extrapulmonary_masses=_masses(v),
        impression_category=v.choice("impression.category", Category),
    )
