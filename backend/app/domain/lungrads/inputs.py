"""Effective field values of a Lung-RADS report -> the engine's ``ExamInput``.

The fields are the physician's values and the LLM's suggestions merged (ontology paths,
``nodules.<id>.<key>`` per nodule); nothing here reads the transcript (ADR 0012 §2). A value the
table cannot use (an unknown value name, a size of 0, a value marked "not determinable") is left
out, so the engine reports the field as missing instead of failing. The exam date comes from the
order and the age from the patient's birth date. One airway nodule and one cyst are read per
exam (owner decision 6, 2026-12-09).
"""

import re
from collections.abc import Mapping, Sequence
from datetime import date
from enum import StrEnum
from typing import TypeGuard, TypeVar

from app.domain.lungrads.models import (
    AirwayNodule,
    Attenuation,
    BonesStatus,
    Calcification,
    CalcificationPattern,
    Category,
    Comparison,
    CoronaryCalcification,
    CystChange,
    CystType,
    Dims,
    Evolution,
    ExamInput,
    Fat,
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
_ISO = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})")
_DMY = re.compile(r"^(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})")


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
        """The string value read as a date (ISO or day/month/year), else None."""
        v = self.raw(path)
        return parse_date(v) if isinstance(v, str) else None


def _positive(value: float | None) -> TypeGuard[float]:
    return isinstance(value, int | float) and not isinstance(value, bool) and value > 0


def parse_date(text: str) -> date | None:
    """A date written as YYYY-MM-DD or DD/MM/YYYY; None for anything else."""
    text = text.strip()
    m = _ISO.match(text)
    parts = (m.group(1), m.group(2), m.group(3)) if m else None
    if parts is None and (m := _DMY.match(text)):
        parts = (m.group(3), m.group(2), m.group(1))
    if parts is None:
        return None
    try:
        return date(int(parts[0]), int(parts[1]), int(parts[2]))
    except ValueError:
        return None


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
        juxtapleural=v.choice(p + "juxtapleural", Juxtapleural),
        cavitary=v.flag(p + "cavitary") is True,
        suspicious_features=v.many(p + "suspicious_features", SuspiciousFeature),
        proven_benign=v.flag(p + "proven_benign") is True,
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
    if cyst is not None or change not in (None, CystChange.BASELINE):
        out.append(
            NoduleInput(
                id=CYST_ID,
                lesion=Lesion.CYST,
                cyst_type=cyst,
                cyst_change=change,
            )
        )
    return out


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
    return ExamInput(
        known_lung_cancer=v.flag("exam.known_lung_cancer") is True,
        age=age_at(birth_date, exam_date),
        age_50_80=v.flag("exam.age_50_80"),
        smoking_status=v.choice("exam.smoking_status", SmokingStatus),
        pack_years=v.number("exam.pack_years", positive=False),
        years_since_quit=v.number("exam.years_since_quit", positive=False),
        exam_date=exam_date,
        comparison=v.choice("exam.comparison", Comparison),
        comparison_date=v.text_date("exam.comparison_date"),
        lungs_fully_evaluable=v.choice("lungs.fully_evaluable", FullyEvaluable),
        lungs_nodule_count=v.choice("lungs.nodule_count", NoduleCount),
        lungs_other_findings=v.many("lungs.other_findings", OtherLungFinding),
        nodules=(*(_nodule(v, nid) for nid in nodule_ids), *_airway_and_cyst(v)),
        lymph_mediastinal_hilar=v.choice("lymph.mediastinal_hilar", LymphNodes),
        incidental_significant=v.flag("incidental.significant") is True,
        aorta_ascending_diameter_mm=v.number("aorta.ascending_diameter_mm"),
        pulmonary_artery_diameter_mm=v.number("pulmonary_artery.diameter_mm"),
        coronary_calcification=v.choice("coronary.calcification", CoronaryCalcification),
        bones_status=v.choice("bones.status", BonesStatus),
        impression_category=v.choice("impression.category", Category),
    )
