"""The findings column of a form pack and its field definitions, as the UI reads them.

Same shape as the TI-RADS and Lung-RADS ones (``GET /field-definitions?form=``): the exam, the
organs of the pack's ``report`` block in print order, one tab per lesion, the conclusion.
"""

from collections.abc import Iterable
from typing import Any

from app.domain.common.pack_report import (
    EXAM_CATEGORY,
    NO_LESION_PHRASE,
    OTHER_CONCLUSION,
    default_label,
)
from app.domain.common.registry import LESION_PREFIX, LONG_SHORT_AXES
from app.forms.fields import FieldKind
from app.forms.ontology import PackField, PackOntology
from app.forms.report import PackReport
from app.messages.pack import AXIS_LABELS, PACK_LAYOUT_TEXT

_UNITS = (("_mm", "mm"), ("_ml", "mL"), ("_ng_ml", "ng/mL"), ("_percent", "%"))


def _unit(key: str, spec: PackField) -> str | None:
    """Unit next to a number, unless the label says it already."""
    if spec.kind is FieldKind.DIMS:
        return "mm"
    if spec.kind is not FieldKind.NUMBER or "(" in spec.label:
        return None
    return next((unit for suffix, unit in _UNITS if key.endswith(suffix)), None)


def _section(sid: str, paths: Iterable[str]) -> dict[str, Any]:
    keys = list(paths)
    return {
        "id": sid,
        "tab": PACK_LAYOUT_TEXT[f"{sid}_tab"],
        "short": PACK_LAYOUT_TEXT[f"{sid}_short"],
        "title": PACK_LAYOUT_TEXT[f"{sid}_title"],
        "prefixes": sorted({f"{key.split('.')[0]}." for key in keys}),
        "rows": [{"path": key} for key in keys],
    }


def pack_layout(onto: PackOntology, report: PackReport) -> dict[str, Any]:
    """Every field of the pack has a row; the exam category is in the category bar instead."""
    exam = [key for key in onto.fields if key.startswith("exam.")]
    placed = [f for s in report.sections.values() for f in s.fields]
    organs = [report.conclusion.statement, *placed]
    lesion = dict.fromkeys(f for line in report.lesion_lines for f in line)
    lesion |= dict.fromkeys(key for key in onto.fields if key.startswith(LESION_PREFIX))
    conclusion = [OTHER_CONCLUSION] if OTHER_CONCLUSION in onto.fields else []
    name = report.lesion_name
    return {
        "sections": [
            _section("exam", exam),
            _section("organs", dict.fromkeys(k for k in organs if k and k not in exam)),
            {
                "id": "lesion",
                "repeat": "nodules",
                "def_prefix": LESION_PREFIX,
                "tab": name,
                "short": "".join(word[0] for word in name.split()).upper(),
                "add": PACK_LAYOUT_TEXT["lesion_add"].format(name=name.lower()),
                "delete": PACK_LAYOUT_TEXT["lesion_delete"].format(name=name.lower()),
                "rows": [{"path": key.removeprefix(LESION_PREFIX)} for key in lesion],
            },
            {**_section("conclusion", conclusion), "prefixes": ["impression."]},
        ],
        "score_categories": [],  # no TI-RADS points: no score strip
    }


def pack_fields(onto: PackOntology) -> dict[str, Any]:
    """Kind, label, options, unit and axes of every field."""
    out: dict[str, Any] = {}
    for key, spec in onto.fields.items():
        listed = spec.kind in (FieldKind.CHOICE, FieldKind.MULTI)
        options = onto.values_of(key).items() if listed else ()
        out[key] = {
            "key": key,
            "kind": spec.kind.value,
            "acr_category": None,
            "label": spec.label,
            "options": [
                {"value": value, "label": v.label, "acr_term": v.acr, "points": None}
                for value, v in options
            ],
            "unit": _unit(key, spec),
        }
        if spec.kind is FieldKind.DIMS:
            axes = spec.axes or LONG_SHORT_AXES
            out[key]["axes"] = [{"key": axis, "label": AXIS_LABELS[axis]} for axis in axes]
    return out


def pack_definitions(
    onto: PackOntology, report: PackReport, name: str, notices: dict[str, str]
) -> dict[str, Any]:
    """Everything ``GET /field-definitions`` says of a form pack."""
    rows = onto.assessment.get("awaiting_review") or []
    return {
        "fields": pack_fields(onto),
        "layout": pack_layout(onto, report),
        "acr_reference": onto.standard.reference,
        "rules_version": onto.standard.rules_version,
        "ontology_version": f"{onto.ontology_version}+{onto.content_hash()}",
        "constraints": [
            {"id": c.get("id"), "severity": c.get("severity"), "source": c.get("source")}
            for c in onto.constraints
        ],
        # the sentences a template may reword: of each section, and the normal conclusion
        "default_phrases": {
            **{key: section.normal for key, section in report.sections.items() if section.normal},
            NO_LESION_PHRASE: report.conclusion.none,
        },
        "default_labels": {
            **{
                key: default_label(section.title)
                for key, section in report.sections.items()
                if section.normal
            },
            NO_LESION_PHRASE: PACK_LAYOUT_TEXT["conclusion_none"],
        },
        # what the codes of `result` say
        "result": {
            "name": name,
            "exam_category": report.conclusion.exam,
            "category_path": EXAM_CATEGORY if EXAM_CATEGORY in onto.fields else None,
            "categories": [
                {"code": c.code, "label": c.label, "management": " ".join(c.management.split())}
                for c in onto.categories()
            ],
            "texts": {
                "notices": notices,
                "awaiting_review": {row["id"]: row["label"] for row in rows},
            },
        },
    }
