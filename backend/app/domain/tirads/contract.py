"""The effective TI-RADS findings in the ``tirads_extraction`` contract the API carries."""

from app.domain.tirads.findings import is_non_mass
from app.schemas.extraction import TiradsExtraction
from app.schemas.findings import FieldState, FieldStatus, FieldValue


def to_contract(fields: dict[str, FieldState], ids: list[int]) -> TiradsExtraction:
    """Effective findings expressed in the tirads_extraction 1.1 contract."""

    def v(path: str) -> FieldValue:
        st = fields.get(path)
        return st.value if st else None

    def ev(path: str) -> str | None:
        st = fields.get(path)
        return (
            st.evidence.phrase
            if st and st.evidence and st.status is not FieldStatus.CONFIRMED
            else None
        )

    def dims(path: str) -> dict[str, float | None]:
        value = v(path)
        return dict(value) if isinstance(value, dict) else {}

    def item(path: str) -> dict[str, FieldValue]:
        return {"value": v(path), "evidence": ev(path)}

    def location(p: str) -> dict[str, FieldValue]:
        return {"lobe": v(p + "lobe"), "segment": v(p + "segment"), "evidence": ev(p + "lobe")}

    nodules: list[dict[str, object]] = []
    non_mass: list[dict[str, object]] = []
    for nid in ids:
        p = f"nodules.{nid}."
        size = {**dims(p + "size"), "evidence": ev(p + "size")}
        if is_non_mass(fields, nid):
            non_mass.append(
                {
                    "kind": v(p + "kind"),
                    "location": location(p),
                    "size": size,
                    "margin": item(p + "margin"),
                    "definition": item(p + "definition"),
                }
            )
            continue
        nodules.append(
            {
                "nodule_id": len(nodules) + 1,
                "location": location(p),
                "size": size,
                **{
                    k: item(p + k)
                    for k in (
                        "composition",
                        "predominant",
                        "echogenicity",
                        "shape",
                        "margin",
                        "definition",
                        "echogenic_foci",
                        "physician_tirads",
                    )
                },
                "other_description": v(p + "other_description"),
            }
        )
    return TiradsExtraction.model_validate(
        {
            "gland": {
                "right_lobe": dims("gland.right_lobe"),
                "left_lobe": dims("gland.left_lobe"),
                "isthmus_thickness_mm": v("gland.isthmus_thickness_mm"),
                "echotexture": v("gland.echotexture"),
                "vascularity": v("gland.vascularity"),
            },
            "nodules": nodules,
            "non_mass_lesions": non_mass,
            "lymph_nodes": {
                **{
                    side: {
                        "impression": v(f"lymph.{side}.status"),
                        "description": v(f"lymph.{side}.description"),
                    }
                    for side in ("right", "left")
                },
                "unsided_description": v("lymph.unsided.description"),
            },
            "other_findings": None,
            "physician_impression": v("impression"),
        }
    )
