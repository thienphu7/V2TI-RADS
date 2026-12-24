"""The TI-RADS fields; their kinds and values come from the ontology.

Paths: ``gland.<key>``, ``nodules.<id>.<key>``, ``lymph.<side>.<key>``, ``comparison``,
``postop.<key>``, ``impression``.
"""

from app.domain.common.registry import FieldRegistry, FieldSpec
from app.forms.tirads import get_ontology
from app.messages.tirads import OPTION_LABELS
from app.schemas.forms import TIRADS_FORM_ID


def _spec(key: str) -> FieldSpec:
    field = get_ontology().field(key)
    return FieldSpec(key, field.kind, field.acr_category, tuple(OPTION_LABELS.get(key, {})))


GLAND_FIELDS = {
    key: _spec(key)
    for key in (
        "gland.right_lobe",
        "gland.left_lobe",
        "gland.right_lobe_volume",
        "gland.left_lobe_volume",
        "gland.isthmus_thickness_mm",
        "gland.echotexture",
        "gland.vascularity",
        "gland.mobility",
    )
}
NODULE_FIELDS = {
    key: _spec(f"nodule.{key}")
    for key in (
        "kind",
        "lobe",
        "segment",
        "detail",
        "size",
        "volume",
        "composition",
        "predominant",
        "echogenicity",
        "shape",
        "margin",
        "definition",
        "echogenic_foci",
        "foci_unspecified",
        "physician_tirads",
        "other_description",
    )
}
# concrete path -> ontology field (lymph fields are the same field on each side)
OTHER_FIELDS = {
    path: _spec(key)
    for path, key in (
        ("lymph.right.status", "lymph.status"),
        ("lymph.right.description", "lymph.description"),
        ("lymph.left.status", "lymph.status"),
        ("lymph.left.description", "lymph.description"),
        ("lymph.unsided.description", "lymph.description"),
        ("comparison", "comparison"),
        ("postop.procedure", "postop.procedure"),
        ("postop.remnant", "postop.remnant"),
        ("postop.bed", "postop.bed"),
        ("impression", "impression"),
    )
}
_DIM_KEYS = ("length_mm", "width_mm", "ap_mm")
TIRADS_REGISTRY = FieldRegistry(
    form_id=TIRADS_FORM_ID,
    report={**GLAND_FIELDS, **OTHER_FIELDS},
    lesion=NODULE_FIELDS,
    dim_keys=_DIM_KEYS,
)
