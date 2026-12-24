"""What the engine is given: faults B1-B6 of the design of 2026-12-24, from field values to view.

Synthetic values only. The exam is on 2026-12-01.
"""

from datetime import date, timedelta

import pytest

from app.domain.lungrads.assess import assess_exam
from app.domain.lungrads.inputs import exam_input, parse_date
from app.domain.lungrads.models import Category, RuleId
from app.schemas.findings import FieldState, FieldStatus
from app.schemas.lungrads import LungRadsView
from tests.unit.domain.lungrads.test_report_completeness import (
    NOW,
    REPORT,
    SYSTEM,
    Values,
    run,
)

EXAM_DATE = NOW.date()


def before(days: int) -> str:
    return (EXAM_DATE - timedelta(days=days)).isoformat()


def nodule(days: int | None = None, **fields: object) -> Values:
    """Nodule 1 with a prior exam `days` earlier (no date when None)."""
    out: Values = {"exam.comparison": "available", "nodules.1.lobe": "right_upper"}
    if days is not None:
        out["exam.comparison_date"] = before(days)
    return {**out, **{f"nodules.1.{k}": v for k, v in fields.items()}}  # type: ignore[dict-item]


def solid(days: int | None, prior: float, now: float, evolution: str | None) -> Values:
    return nodule(
        days,
        attenuation="solid",
        mean_diameter_mm=now,
        prior_size={"long_mm": prior, "short_mm": None},
        evolution=evolution,
    )


def view(values: Values) -> LungRadsView:
    fields = {
        p: FieldState(path=p, value=v, status=FieldStatus.CONFIRMED) for p, v in values.items()
    }
    ids = [1] if any(p.startswith("nodules.") for p in values) else []
    result: LungRadsView = SYSTEM.assess(REPORT, lambda: None, fields, ids).result["lungrads"]
    return result


def message(values: Values, code: str) -> str | None:
    found = [i.message for i in run(values)[1] if i.code == code]
    assert len(found) <= 1, found
    return found[0] if found else None


# -- B1: growth past the limit is always reminded ------------------------------------------------

OVER, WITHIN = "LUNGRADS_GROWTH_INTERVAL_OVER_12_MONTHS", "LUNGRADS_GROWTH_NOT_DICTATED"


@pytest.mark.parametrize("evolution", ["stable", "decreasing", "baseline"])
@pytest.mark.parametrize(
    ("days", "code"), [(360, WITHIN), (365, WITHIN), (366, WITHIN), (367, OVER), (372, OVER)]
)
def test_b1_growth_against_the_dictation_is_reminded_on_both_sides_of_12_months(
    days: int, code: str, evolution: str
) -> None:
    text = message(solid(days, 6, 8.8, evolution), code)
    assert text is not None
    assert text.startswith("Nốt 1: ") and "2.8 mm" in text and f"{days} ngày" in text


@pytest.mark.parametrize("days", [366, 367])
@pytest.mark.parametrize(("now", "reminded"), [(7.5, False), (7.6, True)])
def test_b1_the_limit_itself_is_not_growth(days: int, now: float, reminded: bool) -> None:
    codes = {i.code for i in run(solid(days, 6, now, "stable"))[1]}
    assert bool(codes & {OVER, WITHIN}) is reminded


def test_b1_the_category_does_not_change_on_its_own() -> None:
    # stable, and past 8 mm: by size (note 5), not 4B as a growing nodule
    assert {view(solid(days, 6, 8.8, "stable")).category for days in (360, 372)} == {"4A"}


def test_b1_growth_without_a_date_is_reminded() -> None:
    assert message(solid(None, 6, 8.8, "stable"), "LUNGRADS_GROWTH_INTERVAL_UNKNOWN")


def test_b1_a_dictation_that_agrees_is_not_reminded() -> None:
    for values in (solid(360, 6, 8.8, "growing"), solid(400, 6, 8.8, "slow_growing")):
        assert not {c for i in run(values)[1] if "GROWTH" in (c := i.code)}


def test_b1_growing_that_the_numbers_do_not_show_is_reminded() -> None:
    assert message(solid(360, 6, 7, "growing"), "LUNGRADS_GROWTH_BELOW_THRESHOLD")


# -- B2: dates -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "2026-08-25",
        "25/8/2026",
        "25-08-2026",
        "25 / 8 / 2026",
        "ngày 25/8/2026",
        "25 tháng 8 năm 2026",
        "Ngày 25 tháng 8 năm 2026",
        "25 tháng 8, 2026",
        "25 tháng tám năm 2026",
        "hai mươi lăm tháng tám năm hai nghìn không trăm hai mươi sáu",
        "ngày hai lăm tháng tám năm hai ngàn hai mươi sáu",
        "hai mươi lăm tháng tám năm hai không hai sáu",
    ],
)
def test_b2_a_date_is_read_however_it_is_said(text: str) -> None:
    assert parse_date(text) == date(2026, 8, 25)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("mùng năm tháng năm năm 2025", date(2025, 5, 5)),
        ("mồng một tháng giêng năm 2026", date(2026, 1, 1)),
        ("mười tháng mười hai năm hai nghìn không trăm hai mươi lăm", date(2025, 12, 10)),
        ("ba mươi mốt tháng chạp năm 2025", date(2025, 12, 31)),
        ("mười lăm tháng tư năm hai nghìn không trăm linh chín", date(2009, 4, 15)),
        ("hai mươi tháng mười một năm hai nghìn không trăm hai tư", date(2024, 11, 20)),
        ("21 tháng 10 năm 2025", date(2025, 10, 21)),
    ],
)
def test_b2_spoken_numbers(text: str, expected: date) -> None:
    assert parse_date(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "",
        "năm ngoái",
        "tháng 8 năm 2026",
        "31 tháng 2 năm 2026",
        "25/8",
        "25 tháng 8",
        "8/2026",
        "ba mươi hai tháng tám năm 2026",
        "25 tháng 13 năm 2026",
        "25/8/26",
        "25/8/20265",
    ],
)
def test_b2_an_unclear_date_is_not_guessed(text: str) -> None:
    assert parse_date(text) is None


def test_b2_an_unreadable_date_is_reminded() -> None:
    values: Values = {"exam.comparison": "available", "exam.comparison_date": "tháng 8 năm ngoái"}
    text = message(values, "LUNGRADS_COMPARISON_DATE")
    assert text and "tháng 8 năm ngoái" in text
    assert (
        message({**values, "exam.comparison_date": "2025-08-01"}, "LUNGRADS_COMPARISON_DATE")
        is None
    )


def test_b2_a_prior_exam_after_this_one_is_reminded_and_not_used() -> None:
    values = solid(-1, 6, 8.8, "stable")
    assert message(values, "LUNGRADS_COMPARISON_DATE")
    assert message(values, "LUNGRADS_GROWTH_INTERVAL_UNKNOWN")
    assert message(solid(0, 6, 6, "stable"), "LUNGRADS_COMPARISON_DATE") is None


def test_b2_an_iso_date_is_printed_as_the_department_writes_it() -> None:
    base: Values = {"exam.comparison": "available"}
    assert "ngày 25/08/2026:" in run({**base, "exam.comparison_date": "2026-08-25"})[0]
    assert "ngày 25/8/2026:" in run({**base, "exam.comparison_date": "25/8/2026"})[0]
    spoken = "hai mươi lăm tháng tám năm hai nghìn không trăm hai mươi sáu"
    assert "ngày 25/08/2026:" in run({**base, "exam.comparison_date": spoken})[0]
    assert "ngày tháng 8:" in run({**base, "exam.comparison_date": "tháng 8"})[0]


# -- B3: the kind of follow-up -------------------------------------------------------------------


@pytest.mark.parametrize(
    ("days", "kind"),
    [
        (30, "fu_1_3m"),
        (59, "fu_1_3m"),
        (60, "fu_3m"),
        (136, "fu_3m"),
        (137, "fu_6m"),
        (273, "fu_6m"),
        (274, "annual"),
        (800, "annual"),
    ],
)
def test_b3_the_kind_is_derived_from_the_dates_and_shown_as_derived(days: int, kind: str) -> None:
    v = view(solid(days, 6, 6, "stable"))
    assert (v.follow_up_type, v.follow_up_type_derived) == (kind, True)


def test_b3_the_dictated_kind_wins() -> None:
    v = view({**solid(400, 6, 6, "stable"), "exam.follow_up_type": "fu_6m"})
    assert (v.follow_up_type, v.follow_up_type_derived) == ("fu_6m", False)


def test_b3_without_dates_there_is_no_kind_and_without_a_prior_it_is_the_first() -> None:
    v = view(solid(None, 6, 6, "stable"))
    assert (v.follow_up_type, v.follow_up_type_derived) == (None, False)
    first = view({"exam.comparison": "none", "lungs.nodule_count": "none"})
    assert (first.follow_up_type, first.follow_up_type_derived) == ("baseline", True)


def test_b3_a_repeat_after_a_category_0_is_the_1_to_3_month_one() -> None:
    values = {**solid(100, 7, 7, "stable"), "nodules.1.prior_category": "0"}
    v = view(values)
    assert v.follow_up_type == "fu_1_3m"
    assert v.category == "3"  # by size, as a first reading


def stepped(days: int | None, prior: str, mm: float) -> LungRadsView:
    return view({**solid(days, mm, mm, "stable"), "nodules.1.prior_category": prior})


@pytest.mark.parametrize(
    ("prior", "mm", "days", "rule"),
    [
        ("3", 7, 183, RuleId.N2_STEP_FROM_3),
        ("3", 7, 92, RuleId.P1),
        ("3", 7, 365, RuleId.P1),
        ("4A", 9, 92, RuleId.N3_STEP_FROM_4A),
        ("4A", 9, 183, RuleId.P1),
    ],
)
def test_b3_the_acr_step_needs_its_own_interval(
    prior: str, mm: float, days: int, rule: RuleId
) -> None:
    v = stepped(days, prior, mm)
    assert v.rules == [rule.value]
    values = {**solid(days, mm, mm, "stable"), "nodules.1.prior_category": prior}
    other_interval = message(values, "LUNGRADS_STEP_OTHER_INTERVAL")
    assert (other_interval is not None) is (rule is RuleId.P1)


def test_b3_another_interval_never_steps_below_the_acr_step() -> None:
    # 4A before, now 7 mm (category 3 by size): not 2, which takes two steps
    values = {**solid(365, 9, 7, "decreasing"), "nodules.1.prior_category": "4A"}
    assert view(values).category == "3"


def test_b3_a_step_without_a_known_interval_is_reminded() -> None:
    values = {**solid(None, 7, 7, "stable"), "nodules.1.prior_category": "3"}
    assert view(values).category == "2"  # as before
    assert message(values, "LUNGRADS_STEP_INTERVAL_UNKNOWN")


# -- B4: prior solid component and prior volumes -------------------------------------------------


def part_solid(days: int | None = 200, **fields: object) -> Values:
    return nodule(days, **{"attenuation": "part_solid", "mean_diameter_mm": 12, **fields})


@pytest.mark.parametrize(
    ("prior", "now", "category"), [(3, 4.5, "2"), (3, 4.6, "4B"), (1, 3.9, "4A")]
)
def test_b4_measured_growth_of_the_solid_component(prior: float, now: float, category: str) -> None:
    v = view(
        part_solid(
            prior_size={"long_mm": 12, "short_mm": None},
            solid_component_mm=now,
            prior_solid_component_mm=prior,
        )
    )
    assert v.category == category


def test_b4_component_growth_against_the_dictation_only_reminds() -> None:
    values = part_solid(evolution="stable", solid_component_mm=5, prior_solid_component_mm=3)
    assert view(values).category == "2"
    text = message(values, WITHIN)
    assert text and "phần đặc" in text and "2 mm" in text


def test_b4_prior_volumes_reach_the_engine() -> None:
    values = nodule(200, attenuation="solid", volume_mm3=200, prior_volume_mm3=150, evolution=None)
    assert view(values).category == "4A"  # growing < 8 mm
    component = part_solid(
        None,
        solid_component_volume_mm3=60,
        prior_solid_component_volume_mm3=20,
    )
    exam = exam_input(
        {
            p: FieldState(path=p, value=v, status=FieldStatus.CONFIRMED)
            for p, v in component.items()
        },
        [1],
        EXAM_DATE,
    )
    assert exam.nodules[0].prior_solid_component_volume_mm3 == 20
    solid_growth = assess_exam(exam).nodules[0].solid_growth
    assert solid_growth is not None and solid_growth.delta == 40


def test_b4_prior_values_are_printed() -> None:
    text = run(
        part_solid(
            solid_component_mm=5,
            solid_component_evolution="growing",
            prior_solid_component_mm=3,
            volume_mm3=900,
            prior_volume_mm3=850,
        )
    )[0]
    assert (
        "phần đặc ~ 5 mm (tăng kích thước so với phim đối chiếu, trước ~ 3 mm), "
        "thể tích ~ 900 mm³ (trước ~ 850 mm³)"
    ) in text


# -- B5: a mass in another organ suggests S ------------------------------------------------------

MASSES: list[tuple[str, str | list[str], str]] = [
    ("breast.status", "mass", "khối tuyến vú"),
    ("adrenal.status", "mass", "khối tuyến thượng thận"),
    ("soft_tissue.status", "mass", "khối phần mềm"),
    ("pleura.findings", ["effusion", "mass"], "khối màng phổi"),
]


@pytest.mark.parametrize(("path", "value", "name"), MASSES)
def test_b5_a_mass_outside_the_lungs_suggests_s_and_names_the_organ(
    path: str, value: str | list[str], name: str
) -> None:
    v = view({path: value, "lungs.nodule_count": "none"})
    assert v.suggest_s and v.s_reasons == [path]
    assert not v.s  # suggested, never set
    text = run({path: value})[0]
    assert f"Các bất thường có ý nghĩa khác: {name}." in text


def test_b5_its_description_is_added() -> None:
    values: Values = {"breast.status": "mass", "breast.description": "nốt vú phải ~ 12 mm"}
    assert "ý nghĩa khác: khối tuyến vú (nốt vú phải ~ 12 mm)." in run(values)[0]


@pytest.mark.parametrize(
    ("path", "value"),
    [
        ("breast.status", "normal"),
        ("soft_tissue.status", "other"),
        ("pleura.findings", ["effusion"]),
    ],
)
def test_b5_anything_else_does_not(path: str, value: str | list[str]) -> None:
    assert not view({path: value}).suggest_s


# -- B6: rules that wait for a physician ---------------------------------------------------------


@pytest.mark.parametrize(
    ("values", "rule"),
    [
        (solid(200, 7, 7, "stable"), "P1"),
        (nodule(200, attenuation="ground_glass", mean_diameter_mm=32, evolution="growing"), "P2"),
        (
            {"cyst.type": "thick_walled", "cyst.change": "stable", "lungs.nodule_count": "none"},
            "P4",
        ),
        ({"cyst.type": "thin_walled", "lungs.nodule_count": "none"}, "P5"),
        (
            {
                **nodule(None, attenuation="solid", mean_diameter_mm=16),
                "exam.comparison": "pending",
            },
            "P7",
        ),
    ],
)
def test_b6_a_category_that_rests_on_a_proposed_rule_says_so(values: Values, rule: str) -> None:
    assert view(values).awaiting_review == [rule]
    text = message(values, "LUNGRADS_AWAITING_REVIEW")
    assert text and "chờ bác sĩ duyệt" in text and rule not in text


def test_b6_a_category_from_the_acr_table_does_not() -> None:
    values: Values = {
        **nodule(None, attenuation="solid", mean_diameter_mm=7),
        "exam.comparison": "none",
    }
    assert view(values).awaiting_review == []
    # a proposed rule on a lesion that does not decide the category
    values = {**values, "cyst.type": "thin_walled"}
    assert view(values).awaiting_review == []
    assert message(values, "LUNGRADS_AWAITING_REVIEW") is None


def test_b6_the_suggestion_of_s_says_so_too() -> None:
    values: Values = {"coronary.calcification": "severe", "lungs.nodule_count": "none"}
    assert view(values).awaiting_review == ["P6"]
    text = message(values, "LUNGRADS_SUGGEST_S")
    assert text and "chờ bác sĩ duyệt" in text
    assert message(values, "LUNGRADS_AWAITING_REVIEW") is None


def test_b6_the_physicians_own_category_is_not_marked() -> None:
    values = {**solid(200, 7, 7, "stable"), "impression.category": "3"}
    v = view(values)
    assert (v.category_source, v.awaiting_review) == ("physician", [])


def test_b6_every_proposed_rule_is_a_row_of_the_pack() -> None:
    rows = SYSTEM.ontology.assessment["awaiting_review"]
    assert [r["id"] for r in rows] == ["P1", "P2", "P3", "P4", "P5", "P6", "P7"]
    assert all(r["label"] and r["question"] for r in rows)
    assert {Category(r["category"]) for r in rows if "category" in r} <= set(Category)
