"""From effective field values to the TI-RADS assessment of each nodule."""

from app.domain.common.assessment import not_scored
from app.domain.tirads.render import dims_list
from app.domain.tirads.rules import TiradsRules
from app.domain.tirads.scoring import (
    NoduleFeatures,
    assess,
    location_tags,
    with_physician_level,
)
from app.schemas.assessment import NoduleAssessment, TrStatus
from app.schemas.findings import FieldState, FieldStatus, FieldValue


def _str(value: FieldValue) -> str | None:
    return value if isinstance(value, str) else None


def features_of(fields: dict[str, FieldState], nid: int) -> NoduleFeatures:
    """What the scoring reads of one nodule."""

    def v(key: str) -> FieldValue:
        st = fields.get(f"nodules.{nid}.{key}")
        return st.value if st else None

    foci = v("echogenic_foci")
    return NoduleFeatures(
        composition=_str(v("composition")),
        echogenicity=_str(v("echogenicity")),
        shape=_str(v("shape")),
        margin=_str(v("margin")),
        echogenic_foci=tuple(foci) if isinstance(foci, list) and foci else None,
        dimensions_mm=tuple(dims_list(v("size"))),
        predominant=_str(v("predominant")),
        locations=location_tags(_str(v("lobe")), _str(v("detail")), _str(v("margin"))),
    )


def is_non_mass(fields: dict[str, FieldState], nid: int) -> bool:
    """Whether the item is a non-mass lesion (no TI-RADS) rather than a nodule."""
    st = fields.get(f"nodules.{nid}.kind")
    return st is not None and st.value not in (None, "nodule")


def assess_nodule(fields: dict[str, FieldState], nid: int, rules: TiradsRules) -> NoduleAssessment:
    """TI-RADS assessment of one nodule; a non-mass lesion is not scored."""
    if is_non_mass(fields, nid):
        return not_scored(nid, tuple(dims_list(fields[f"nodules.{nid}.size"].value)))
    features = features_of(fields, nid)
    a = assess(nid, features, rules)
    # a level the physician confirmed reading is the reported one; a level only heard in the
    # dictation stays a suggestion that is compared with the points
    stated = fields.get(f"nodules.{nid}.physician_tirads")
    if (
        stated is not None
        and stated.status is FieldStatus.CONFIRMED
        and isinstance(stated.value, str)
        and stated.value in rules.recommendations_mm
        and not (stated.value == a.tr_level and a.tr_status is TrStatus.COMPLETE)
    ):
        return with_physician_level(a, stated.value, rules, features.locations)
    return a
