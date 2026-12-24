"""How the findings column is laid out: sections, their rows and when a row shows.

The UI draws its findings panel from this layout (served in ``GET /field-definitions``) instead
of row lists of its own, so a second RADS system brings its own layout and the UI stays the same.
Text comes from ``messages/tirads.py``; every path must be a field of the registry (``fields.py``).

Row paths of a repeated section (``repeat: nodules``) are relative to one lesion:
``lobe`` is ``nodules.<id>.lobe``, whose field definition is ``nodule.lobe``.

``show_if`` is a list of conditions, any of which shows the row:
``{"has_value": path}``, ``{"template_kind": kind}`` or ``{"equals": {"path": p, "value": v}}``
(paths in a repeated section are relative to the lesion). A row without ``show_if`` always shows.
"""

from typing import Any

from app.messages.tirads import FINDINGS_LAYOUT_TEXT as T


def _rows(*paths: str) -> list[dict[str, Any]]:
    return [{"path": p} for p in paths]


def _any(path: str, *conditions: dict[str, Any]) -> dict[str, Any]:
    return {"path": path, "show_if": list(conditions)}


_POSTOP_SHOWN = (
    {"template_kind": "postop"},
    {"has_value": "postop.procedure"},
    {"has_value": "postop.bed"},
)

TIRADS_LAYOUT: dict[str, Any] = {
    "sections": [
        {
            "id": "gland",
            "tab": T["gland_tab"],
            "short": T["gland_short"],
            "title": T["gland_title"],
            "prefixes": ["gland."],
            "rows": _rows(
                "gland.right_lobe",
                "gland.right_lobe_volume",
                "gland.left_lobe",
                "gland.left_lobe_volume",
                "gland.echotexture",
                "gland.vascularity",
                "gland.isthmus_thickness_mm",
            ),
        },
        {
            "id": "lesion",
            "repeat": "nodules",
            "def_prefix": "nodule.",
            "tab": T["nodule_tab"],
            "short": T["nodule_short"],
            "add": T["nodule_add"],
            "delete": T["nodule_delete"],
            "rows": [
                *_rows("lobe", "segment", "detail", "size", "volume", "composition"),
                _any(
                    "predominant",
                    {"equals": {"path": "composition", "value": "mixed_cystic_solid"}},
                ),
                *_rows(
                    "echogenicity",
                    "shape",
                    "margin",
                    "definition",
                    "echogenic_foci",
                    "other_description",
                    "kind",
                ),
            ],
            # a non-mass lesion is read in full (location, size, definition, margin), never scored
            "non_mass": {
                "tab": T["non_mass_tab"],
                "short": T["non_mass_short"],
                "title": T["non_mass_title"],
                "delete": T["non_mass_delete"],
                "score_note": T["non_mass_score_note"],
                "rows": _rows("kind", "lobe", "segment", "detail", "size", "margin", "definition"),
            },
        },
        {
            "id": "other",
            "tab": T["other_tab"],
            "short": T["other_short"],
            "title": T["other_title"],
            "prefixes": ["lymph.", "comparison", "postop.", "impression"],
            "rows": [
                *_rows(
                    "lymph.right.status",
                    "lymph.right.description",
                    "lymph.left.status",
                    "lymph.left.description",
                ),
                _any("lymph.unsided.description", {"has_value": "lymph.unsided.description"}),
                _any("comparison", {"template_kind": "follow_up"}, {"has_value": "comparison"}),
                _any("postop.procedure", *_POSTOP_SHOWN),
                _any("postop.remnant", *_POSTOP_SHOWN),
                _any("postop.bed", *_POSTOP_SHOWN),
            ],
            "impression": {
                "path": "impression",
                "label": T["impression_label"],
                "empty": T["impression_empty"],
                "note": T["impression_note"],
            },
        },
    ],
    # the ACR categories summed on the score strip of a nodule, in ACR order
    "score_categories": [
        {"key": key, "label": T[f"score_{key}"]}
        for key in ("composition", "echogenicity", "shape", "margin", "echogenic_foci")
    ],
}

# fields in the registry that the findings column does not show as a row: the physician's
# TI-RADS level is the score strip, and the others are read and printed but not edited there
HIDDEN_FIELDS = frozenset({"gland.mobility", "nodule.foci_unspecified", "nodule.physician_tirads"})


def unit_of(key: str, kind: str) -> str | None:
    """Unit printed next to a number: volumes are read from the machine in ml, the rest in mm."""
    if kind not in ("number", "dims"):
        return None
    return "ml" if key.endswith("volume") else "mm"
