"""The O-RADS ultrasound pack: complete, consistent with itself, and one row for every lesion."""

import itertools

import pytest

from app.core.config import Settings
from app.forms import load_form_packs, pack_ontology
from app.forms.fields import FieldKind

FORM = "orads-us-2022"
ONTO, RAW = pack_ontology("data/forms", FORM)
TABLE = RAW["assessment"]
LIMITS = RAW["thresholds"]


def test_it_is_a_draft_that_nothing_offers_by_default() -> None:
    pack = load_form_packs("data/forms", [FORM]).default
    assert pack.version.endswith("-draft") and ONTO.ontology_version.endswith("-draft")
    assert FORM not in Settings(_env_file=None).forms
    assert not [f for f in ONTO.fields.values() if "patterns" in (f.model_extra or {})]


def test_the_categories_are_those_of_the_standard() -> None:
    assert [c.code for c in ONTO.categories()] == ["0", "1", "2", "3", "4", "5"]
    # of category 2 the management depends on the lesion: see `management_rows`
    assert [c.code for c in ONTO.categories() if not c.management] == ["2"]


def test_every_value_is_text_and_explained() -> None:
    for key, spec in ONTO.fields.items():
        values = ONTO.values_of(key)
        assert all(isinstance(v, str) for v in RAW["fields"][key].get("values", {})), key
        assert bool(values) == (spec.kind in (FieldKind.CHOICE, FieldKind.MULTI)), key
        for value, v in values.items():
            said = v.say or spec.values_from
            assert said or value in ("other", "abnormal", "uncertain"), f"{key}={value}"


def test_rules_and_constraints_name_fields_and_values_that_exist() -> None:
    rows = [
        *TABLE["rules"],
        *TABLE["exam"]["upgrades"],
        *TABLE["management_rows"],
        *RAW["constraints"],
    ]
    assert len({r["id"] for r in rows}) == len(rows)
    for row in rows:
        assert row["source"], row["id"]
        assert set(row.get("size", {}).values()) <= set(LIMITS), row["id"]
        for key, allowed in {
            **row.get("when", {}),
            **row.get("if", {}),
            **row.get("forbid", {}),
        }.items():
            assert set(allowed) <= set(ONTO.values_of(key)), row["id"]


def test_the_report_places_every_finding_once() -> None:
    report = RAW["report"]
    placed = [f for s in report["sections"].values() for f in s["fields"]]
    placed += [f for line in report["lesion_lines"] for f in line]
    assert len(placed) == len(set(placed))
    elsewhere = {k for k in ONTO.fields if k.startswith(("exam.", "impression."))}
    elsewhere |= {"adnexa.lesion", "nodule.physician_category"}
    assert set(placed) | elsewhere == set(ONTO.fields)
    for name, section in report["sections"].items():
        assert any(v.benign for f in section["fields"] for v in ONTO.values_of(f).values()), name


def holds(row: dict, said: dict[str, str], size: float) -> bool:
    limit = {k: LIMITS[v] for k, v in row.get("size", {}).items()}
    return (
        all(said.get(k) in v for k, v in row["when"].items())
        and size >= limit.get("min", 0)
        and size > limit.get("gt", 0)
        and size <= limit.get("max", size)
        and size < limit.get("lt", size + 1)
    )


def expected(said: dict[str, str], size: float) -> str | None:
    """The ACR table, written a second time from the page."""
    kind, menopause = said["nodule.type"], said["exam.menopause"]
    smooth, flow = said["nodule.contour"] == "smooth", int(said["nodule.color_score"])
    large = size >= 100
    if kind == "corpus_luteum":
        return "1" if menopause == "pre" else None
    if kind in ("follicle", "simple_cyst"):
        if size <= 30:
            return {"pre": "1", "uncertain": None}.get(menopause, "2")
        return "3" if large else "2"
    if kind == "hemorrhagic_cyst" and menopause not in ("pre", "post_early"):
        return None
    if kind in ("hemorrhagic_cyst", "dermoid", "endometrioma"):
        return "3" if large else "2"
    if kind in ("paraovarian_cyst", "inclusion_cyst", "hydrosalpinx"):
        return "2"
    if kind in ("unilocular", "bilocular"):
        if smooth:
            return "3" if large else "2"
        return "3" if kind == "unilocular" else "4"
    if kind == "multilocular":
        return "3" if smooth and flow < 4 and not large else "4"
    if kind == "unilocular_solid":
        return "5" if said["nodule.papillary"] == "ge4" else "4"
    if kind in ("bilocular_solid", "multilocular_solid"):
        return "5" if flow >= 3 else "4"
    if not smooth or flow == 4:
        return "5"
    return "3" if flow == 1 or said["nodule.shadowing"] == "present" else "4"


READ = ("exam.menopause", "nodule.contour", "nodule.color_score", "nodule.papillary")
READ += ("nodule.shadowing",)


@pytest.mark.parametrize("kind", ONTO.values_of("nodule.type"))
def test_every_lesion_has_the_category_of_the_table_from_one_row(kind: str) -> None:
    for values in itertools.product(*(ONTO.values_of(k) for k in READ)):
        said = {"nodule.type": kind, **dict(zip(READ, values, strict=True))}
        for size in (8, 30, 30.1, 50, 50.1, 99.9, 100, 150):
            want = expected(said, size)
            found = [r["category"] for r in TABLE["rules"] if holds(r, said, size)]
            assert found == ([want] if want else []), (said, size)


def test_a_category_2_lesion_has_one_management_once_menopause_is_known() -> None:
    def text(kind: str, menopause: str, size: float) -> str:
        said = {"nodule.type": kind, "exam.menopause": menopause}
        return next(r["text"] for r in TABLE["management_rows"] if holds(r, said, size))

    none, year = "Không cần theo dõi thêm.", "Siêu âm lại sau 12 tháng."
    half_year, months = "Siêu âm lại sau 6 tháng.", "Siêu âm lại sau 2-3 tháng."
    assert [text("simple_cyst", "pre", s) for s in (30.1, 50, 50.1, 99)] == [none, none, year, year]
    assert [text("simple_cyst", "post", s) for s in (30, 30.1, 99)] == [none, year, year]
    assert [text("bilocular", "pre", s) for s in (30, 30.1)] == [none, half_year]
    assert [text("unilocular", "post_late", s) for s in (30, 30.1)] == [year, half_year]
    assert [text("hemorrhagic_cyst", "pre", s) for s in (50, 50.1)] == [none, months]
    assert text("dermoid", "pre", 30).startswith("Có thể")
    assert text("dermoid", "post", 30.1).startswith("Nếu không phẫu thuật")
    assert text("endometrioma", "pre", 40) != text("endometrioma", "post", 40)
