"""The Lung-RADS findings column: sections, rows and when a row shows.

Same structure as the TI-RADS layout (``domain/tirads/layout.py``), served in
``GET /field-definitions?form=``: Thông tin ca | Phổi | Nốt (one per nodule) |
Đường thở / Nang | Ngoài phổi + S | Kết luận. Every path is a field of the Lung-RADS pack
ontology; lesion rows are relative to one nodule (``attenuation`` is ``nodules.<id>.attenuation``,
defined as ``nodule.attenuation``). There is no TI-RADS score strip: the UI draws the Lung-RADS
category bar from ``CATEGORY_PATH`` and ``S_PATH`` instead.
"""

from collections.abc import Collection
from typing import Any

from app.messages.lungrads import LUNG_LAYOUT_TEXT as T

# the exam category the physician reads, and the S modifier (ontology assessment.modifiers.S)
CATEGORY_PATH = "impression.category"
S_PATH = "incidental.significant"


def _rows(*paths: str) -> list[dict[str, Any]]:
    return [{"path": p} for p in paths]


def _when(path: str, *conditions: dict[str, Any]) -> dict[str, Any]:
    return {"path": path, "show_if": list(conditions)}


def _equals(path: str, value: str) -> dict[str, Any]:
    return {"equals": {"path": path, "value": value}}


def _has(path: str) -> dict[str, Any]:
    return {"has_value": path}


def _section(sid: str, prefixes: list[str], rows: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "id": sid,
        "tab": T[f"{sid}_tab"],
        "short": T[f"{sid}_short"],
        "title": T[f"{sid}_title"],
        "prefixes": prefixes,
        "rows": rows,
    }


_PART_SOLID = _equals("attenuation", "part_solid")
_JUXTAPLEURAL = tuple(
    _equals("juxtapleural", v) for v in ("perifissural", "costal_pleura", "mediastinal_pleura")
)
_AIRWAY_NODULE = (
    _equals("airway.nodule", "subsegmental"),
    _equals("airway.nodule", "segmental_or_proximal"),
)
_EXTRAPULMONARY = (
    "pleura.status",
    "pleura.findings",
    "pleura.description",
    "lymph.mediastinal_hilar",
    "lymph.description",
    "heart.status",
    "heart.description",
    "aorta.ascending_diameter_mm",
    "pulmonary_artery.diameter_mm",
    "aorta.status",
    "aorta.wall_calcification",
    "coronary.calcification",
    "coronary.description",
    "valve.description",
    "esophagus.status",
    "esophagus.description",
    "bones.status",
    "bones.description",
    "soft_tissue.status",
    "soft_tissue.description",
    "breast.status",
    "breast.description",
    "neck_base.status",
    "neck_base.description",
    "adrenal.status",
    "adrenal.description",
    "upper_abdomen.description",
    "devices.status",
    "devices.description",
    S_PATH,
    "incidental.description",
)

# every field of every Lung-RADS pack; ``layout_of`` keeps those of one pack
_ALL: dict[str, Any] = {
    "sections": [
        _section(
            "exam",
            ["exam."],
            [
                *_rows(
                    "exam.clinical_diagnosis",
                    "exam.known_lung_cancer",
                    "exam.age_50_80",
                    "exam.smoking_status",
                    "exam.pack_years",
                ),
                _when(
                    "exam.years_since_quit",
                    _equals("exam.smoking_status", "former"),
                    _has("exam.years_since_quit"),
                ),
                *_rows("exam.uspstf_eligible", "exam.comparison"),
                _when(
                    "exam.comparison_date",
                    _equals("exam.comparison", "available"),
                    _has("exam.comparison_date"),
                ),
                _when(
                    "exam.follow_up_type",
                    _equals("exam.comparison", "available"),
                    _has("exam.follow_up_type"),
                ),
                _when(
                    "exam.prior_category_0",
                    _equals("exam.comparison", "available"),
                    _has("exam.prior_category_0"),
                ),
                *_rows("exam.dlp_mgy_cm", "exam.image_quality", "exam.image_quality_pct"),
            ],
        ),
        _section(
            "lungs",
            ["lungs."],
            _rows(
                "lungs.fully_evaluable",
                "lungs.nodule_count",
                "lungs.consolidation",
                "lungs.chronic_nodular_disease",
                "lungs.other_findings",
                "lungs.other_description",
            ),
        ),
        {
            "id": "lesion",
            "repeat": "nodules",
            "def_prefix": "nodule.",
            "tab": T["nodule_tab"],
            "short": T["nodule_short"],
            "add": T["nodule_add"],
            "delete": T["nodule_delete"],
            "rows": [
                *_rows("lobe", "series", "image", "attenuation", "size", "mean_diameter_mm"),
                _when("solid_component_mm", _PART_SOLID, _has("solid_component_mm")),
                *_rows("measurement", "volume_mm3"),
                _when(
                    "solid_component_volume_mm3", _PART_SOLID, _has("solid_component_volume_mm3")
                ),
                *_rows("shape_2d", "shape_3d", "margin", "fat", "calcification"),
                _when(
                    "calcification_pattern",
                    _equals("calcification", "benign"),
                    _equals("calcification", "nonspecific"),
                    _has("calcification_pattern"),
                ),
                *_rows("evolution"),
                _when("solid_component_evolution", _PART_SOLID, _has("solid_component_evolution")),
                *_rows("prior_size"),
                _when("prior_solid_component_mm", _PART_SOLID, _has("prior_solid_component_mm")),
                _when("prior_volume_mm3", _has("volume_mm3"), _has("prior_volume_mm3")),
                _when(
                    "prior_solid_component_volume_mm3",
                    _has("solid_component_volume_mm3"),
                    _has("prior_solid_component_volume_mm3"),
                ),
                *_rows("prior_category", "juxtapleural"),
                *(
                    _when(path, *_JUXTAPLEURAL, _has(path))
                    for path in ("pleural_contact", "pleural_tenting")
                ),
                *_rows("cavitary"),
                *_rows("suspicious_features"),
                _when("proven_benign", _equals("prior_category", "4B"), _has("proven_benign")),
                _when("pet_ct_negative", _has("prior_category"), _has("pet_ct_negative")),
                _when("resolved", _has("prior_category"), _has("resolved")),
                *_rows("physician_category", "other_description"),
            ],
        },
        _section(
            "airway_cyst",
            ["airway.", "cyst."],
            [
                _rows("airway.nodule")[0],
                _when("airway.evolution", *_AIRWAY_NODULE, _has("airway.evolution")),
                _when(
                    "airway.contains_air",
                    _equals("airway.nodule", "segmental_or_proximal"),
                    _has("airway.contains_air"),
                ),
                _when("airway.description", *_AIRWAY_NODULE, _has("airway.description")),
                *_rows("cyst.type"),
                _when("cyst.lobe", _has("cyst.type"), _has("cyst.lobe")),
                _when("cyst.change", _has("cyst.type"), _has("cyst.change")),
                _when(
                    "cyst.component",
                    _equals("cyst.type", "multilocular"),
                    _has("cyst.component"),
                ),
                _when(
                    "cyst.component_change",
                    _equals("cyst.component", "ground_glass"),
                    _equals("cyst.component", "solid"),
                    _has("cyst.component_change"),
                ),
                _when("cyst.description", _has("cyst.type"), _has("cyst.description")),
            ],
        ),
        _section(
            "extrapulmonary",
            [
                "pleura.",
                "lymph.",
                "heart.",
                "aorta.",
                "pulmonary_artery.",
                "coronary.",
                "valve.",
                "esophagus.",
                "bones.",
                "soft_tissue.",
                "breast.",
                "neck_base.",
                "adrenal.",
                "upper_abdomen.",
                "devices.",
                "incidental.",
            ],
            _rows(*_EXTRAPULMONARY),
        ),
        _section(
            "conclusion",
            ["impression.", "recommendation"],
            _rows("impression.other", "recommendation"),
        ),
    ],
    # Lung-RADS has no TI-RADS points: no score strip
    "score_categories": [],
}


def layout_of(fields: Collection[str]) -> dict[str, Any]:
    """The findings column of a pack: the rows whose field it has."""
    sections = [
        {
            **section,
            "rows": [
                r for r in section["rows"] if section.get("def_prefix", "") + r["path"] in fields
            ],
        }
        for section in _ALL["sections"]
    ]
    return {**_ALL, "sections": sections}


# flags whose "no" is a finding of its own: the UI offers both answers
YES_NO_FIELDS = frozenset({"nodule.pleural_contact", "nodule.pleural_tenting"})

# fields not shown as a row: the exam category is the category bar (CATEGORY_PATH)
HIDDEN_FIELDS = frozenset({CATEGORY_PATH})

_UNIT_SUFFIXES = (("_mm3", "mm³"), ("_mm", "mm"), ("_mgy_cm", "mGy.cm"), ("_pct", "%"))


def unit_of(key: str, kind: str) -> str | None:
    """Unit printed next to a number or dims field, read from the field key's suffix."""
    if kind == "dims":
        return "mm"
    if kind != "number":
        return None
    return next((unit for suffix, unit in _UNIT_SUFFIXES if key.endswith(suffix)), None)
