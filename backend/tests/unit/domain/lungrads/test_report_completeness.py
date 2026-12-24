"""No value of the Lung-RADS form is lost, and no normal sentence stands over an abnormal one.

Every value of every pack field is set, one at a time, in both templates of each Lung-RADS
pack, and goes through the engine, the report and the reminders. Rules of the approved design
(2026-12-24, section 1):

1. an abnormal value never prints the normal sentence of its organ;
2. a value is in the report or a reminder names it. What is left out on purpose is listed here.

A field added to the pack is covered without a change to this file.
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Any, cast

import pytest

from app.domain.common.extraction_result import ExtractionResult
from app.domain.common.fields import ResolvedOverrides
from app.domain.common.registry import LESION_PREFIX
from app.domain.lungrads.render import DEFAULT_PHRASES
from app.forms.fields import FieldKind
from app.schemas.assessment import Issue
from app.schemas.findings import FieldState, FieldStatus, FieldValue
from app.schemas.reports import Order, Patient, SlmStatus, StoredReport
from app.services.rads.base import Findings
from app.services.rads.lungrads import LungRadsSystem
from tests.unit.domain.lungrads.ontology_data import V2022, V2026

SYSTEM = LungRadsSystem.load("data/forms")
SYSTEMS = {V2022: SYSTEM, V2026: LungRadsSystem.load("data/forms", V2026)}
KINDS = ("normal", "nodule")
NOW = datetime(2026, 12, 1, 8)
REPORT = StoredReport(
    id="r",
    patient_id="p",
    template_id="lungrads-nodule",
    form_id=SYSTEM.form_id,
    form_version="0.1-draft",
    created_at=NOW,
    updated_at=NOW,
    order=Order(ordered_at=NOW, service="CT", order_name="LDCT", clinical_diagnosis="Tầm soát"),
)
Values = dict[str, FieldValue]

# -- left out on purpose ---------------------------------------------------------------------------

# kept with the case, not part of the department's report
ADMINISTRATIVE = {
    "exam.clinical_diagnosis",  # the order's diagnosis is printed
    "exam.age_50_80",
    "exam.smoking_status",
    "exam.pack_years",
    "exam.years_since_quit",
    "exam.uspstf_eligible",
    "exam.image_quality",
    "exam.image_quality_pct",
    "nodule.measurement",
    # compared with the computed category (LUNGRADS_NODULE_MISMATCH); the exam category is printed
    "nodule.physician_category",
}
# values that say the same as saying nothing
NEUTRAL = {
    ("nodule.evolution", "baseline"),
    ("nodule.solid_component_evolution", "baseline"),
    ("airway.evolution", "baseline"),
    ("cyst.change", "baseline"),
    ("nodule.juxtapleural", "none"),
    ("lungs.fully_evaluable", "yes"),
    ("lungs.nodule_count", "none"),  # the normal sentences say it ...
    ("airway.nodule", "none"),  # ... and this, unless there is another lung finding
    ("lungs.consolidation", "none"),
    ("cyst.component", "none"),
    ("cyst.component_change", "baseline"),
}
# the fields a value needs around it to mean something; every value is also tried on its own
PARENTS: dict[str, Values] = {
    "exam.comparison_date": {"exam.comparison": "available"},
    "airway.": {"airway.nodule": "segmental_or_proximal"},
    "cyst.component_change": {"cyst.type": "multilocular", "cyst.component": "solid"},
    "cyst.component": {"cyst.type": "multilocular"},
    "cyst.": {"cyst.type": "thick_walled"},
    "nodule.solid_component": {"nodules.1.attenuation": "part_solid"},
    "nodule.": {
        "exam.comparison": "available",
        "exam.comparison_date": "2026-06-01",
        "nodules.1.attenuation": "solid",
        "nodules.1.lobe": "right_upper",
        "nodules.1.mean_diameter_mm": 9,
    },
}

# -- normal sentences ------------------------------------------------------------------------------

NORMAL_VALUES = {"normal", "none", "absent", "yes", "baseline"}
_LUNGS = ("lungs_normal",)
_NODULES = ("lungs_normal", "conclusion_normal")
# sentences that may not be printed while a field with this prefix has an abnormal value
DENIED: dict[str, tuple[str, ...]] = {
    "lungs.nodule_count": _NODULES,
    "lungs.fully_evaluable": _NODULES,
    "lungs.": _LUNGS,
    "nodule.": _NODULES,
    "airway.": (*_NODULES, "airway"),
    "cyst.": _NODULES,
    "pleura.": ("pleura",),
    "lymph.": ("lymph_nodes",),
    "heart.": ("heart",),
    "aorta.status": ("great_vessels",),
    "coronary.": ("coronary",),
    "esophagus.": ("esophagus",),
    "bones.": ("bones",),
    "soft_tissue.": ("soft_tissue",),
    "breast.": ("breast",),
    "neck_base.": ("neck_base",),
    "adrenal.": ("adrenal",),
    "devices.": ("devices",),
    "incidental.": ("conclusion_other",),
}


def _first(table: dict[str, Any], key: str) -> Any:
    return next((v for prefix, v in table.items() if key.startswith(prefix)), None)


def path_of(key: str) -> str:
    return f"nodules.1.{key.removeprefix(LESION_PREFIX)}" if key.startswith(LESION_PREFIX) else key


def run(
    values: Values,
    kind: str = "nodule",
    status: FieldStatus = FieldStatus.CONFIRMED,
    system: LungRadsSystem = SYSTEM,
) -> tuple[str, list[Issue], set[str]]:
    """Description and conclusion as printed, the reminders, and the fields that were printed."""
    fields = {p: FieldState(path=p, value=v, status=status) for p, v in values.items()}
    ids = sorted({int(p.split(".")[1]) for p in values if p.startswith("nodules.")})
    template = next(t for t in system.templates.values() if t.kind == kind)
    assessed = system.assess(REPORT, lambda: None, fields, ids)
    found = Findings(
        extraction=ExtractionResult(suggestions={}, nodule_ids=ids, nodule_evidence={}),
        slm_status=cast(SlmStatus, None),
        resolved=cast(ResolvedOverrides, None),
        fields=fields,
        ids=ids,
        assessed=assessed,
    )
    view = system.build_view(REPORT, cast(Patient, None), template, found, [])
    lines = [line for s in view.report.sections for line in s.lines]
    printed = {sp.field for line in lines for sp in line.spans if sp.field}
    return "\n".join(line.text for line in lines), view.issues, printed


def values_of(system: LungRadsSystem, key: str) -> Iterator[FieldValue]:
    onto = system.ontology
    kind = onto.fields[key].kind
    if kind is FieldKind.CHOICE:
        yield from onto.values_of(key)
    elif kind is FieldKind.MULTI:
        yield from ([v] for v in onto.values_of(key))
    elif kind is FieldKind.FLAG:
        yield True  # False says the finding is not there
    elif kind is FieldKind.NUMBER:
        yield 17
    elif kind is FieldKind.DIMS:
        yield {"long_mm": 17, "short_mm": 13}
    else:
        yield "2026-01-17" if key.endswith("_date") else "mô tả riêng số 17"


def one(value: FieldValue) -> FieldValue:
    return value[0] if isinstance(value, list) else value


def is_normal(value: FieldValue) -> bool:
    return isinstance(value, str) and value in NORMAL_VALUES


def is_neutral(key: str, value: FieldValue) -> bool:
    return isinstance(value, str) and (key, value) in NEUTRAL


ALL = [
    pytest.param(system, key, value, kind, id=f"{form_id}-{key}={one(value)}-{kind}")
    for form_id, system in SYSTEMS.items()
    for key in system.ontology.fields
    for value in values_of(system, key)
    for kind in KINDS
]


def test_the_lists_name_fields_and_values_of_the_packs() -> None:
    for system in SYSTEMS.values():
        onto = system.ontology
        assert set(onto.fields) >= ADMINISTRATIVE
        for key, value in NEUTRAL:
            assert key not in onto.fields or value in onto.values_of(key), (key, value)
    assert {key for key, _ in NEUTRAL} <= set().union(
        *(s.ontology.fields for s in SYSTEMS.values())
    )


@pytest.mark.parametrize("with_parent", [True, False], ids=["in-context", "alone"])
@pytest.mark.parametrize(("system", "key", "value", "kind"), ALL)
def test_a_value_is_printed_or_named_by_a_reminder(
    system: LungRadsSystem, key: str, value: FieldValue, kind: str, with_parent: bool
) -> None:
    if key in ADMINISTRATIVE or is_neutral(key, value):
        return
    context: Values = {}
    if with_parent:
        for prefix, parents in PARENTS.items():
            if key.startswith(prefix):
                context = {**parents, **context}
    elif key.startswith(LESION_PREFIX):
        context = {"nodules.1.series": None}  # the nodule exists, nothing else is said of it
    path = path_of(key)
    onto = system.ontology
    text, issues, printed = run({**context, path: value}, kind, system=system)
    label = onto.fields[key].label.casefold()
    if any(path == i.field or label in i.message.casefold() for i in issues if i.field):
        return
    if is_normal(value):
        assert path in printed, f"{key}={value} is neither printed nor named\n{text}"
        return
    # the text changes with the value, so a reader can tell which one was given
    others = [v for v in values_of(system, key) if v != value]
    texts = [run({**context, path: other}, kind, system=system)[0] for other in others]
    assert text not in [run({**context, path: None}, kind, system=system)[0], *texts], (
        f"{key}={value} is neither printed nor named\n{text}"
    )
    if onto.fields[key].kind in (FieldKind.NUMBER, FieldKind.TEXT, FieldKind.DIMS):
        assert "17" in text


@pytest.mark.parametrize(("system", "key", "value", "kind"), ALL)
def test_no_normal_sentence_stands_over_an_abnormal_value(
    system: LungRadsSystem, key: str, value: FieldValue, kind: str
) -> None:
    denied = _first(DENIED, key)
    if denied is None or is_normal(one(value)):
        return
    text, _, _ = run({path_of(key): value}, kind, system=system)
    template = next(t for t in system.templates.values() if t.kind == kind)
    labels = {b.type.value: b.label for b in template.blocks if b.label}
    for phrase in denied:
        # the heart and the bones share one sentence: the block's label tells them apart
        lead = f"{labels[phrase]}: " if phrase in labels else ""
        sentence = f"{lead}{DEFAULT_PHRASES[phrase]}.".casefold()
        said = [x for x in text.casefold().splitlines() if x.endswith(sentence)]
        assert not said, f"{key}={value} prints the normal sentence {phrase!r}\n{text}"
