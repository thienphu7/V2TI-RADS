"""LI-RADS CT/MRI v2018 against the rows of its pack, and what an observation still needs."""

import itertools
from datetime import date
from typing import Any

import pytest

from app.domain.lirads.assess import Rules, assess, measured_growth
from app.domain.lirads.observation import JUDGED, Notice, Observation, categorize
from app.forms import pack_ontology
from app.messages.lirads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult

ONTO, RAW = pack_ontology("data/forms", "lirads-ctmr-2018")
TABLE = RAW["assessment"]
RULES = Rules.of_pack(RAW)
LIMITS = RULES.limits
SIZES = [9.9, 10, 15, 19.9, 20, 45]
EXAM_DATE = date(2027, 1, 2)
FEATURES = [[*ONTO.values_of(f"nodule.{key}")] for key in ("aphe", "washout", "capsule", "growth")]


def holds(row: dict[str, Any], o: Observation) -> bool:
    """Whether a row of the pack's table is met."""
    said = {"nodule.aphe": o.aphe, "nodule.washout": o.washout}
    said |= {"nodule.capsule": o.capsule, "nodule.growth": o.growth}
    count = sum(said[k] in v for f in TABLE["additional_features"] for k, v in f.items())
    size, limits = o.size_mm or 0, {k: RAW["thresholds"][v] for k, v in row["size"].items()}
    return (
        count in row["additional"]
        and all(said[key] in allowed for key, allowed in row["when"].items())
        and limits.get("min", 0) <= size < limits.get("lt", 10_000)
    )


def test_every_combination_gives_the_category_and_id_of_the_one_row_that_holds() -> None:
    reached = set()
    for size, *read in itertools.product(SIZES, *FEATURES):
        o = Observation(size, None, *read)
        found = categorize(o, LIMITS)
        if o.aphe == "rim" or o.washout == "peripheral":
            assert found.category == "LR-M", o
            continue
        rows = [row for row in TABLE["rules"] if holds(row, o)]
        assert [(r["category"],) for r in rows] == [(found.category,)], o
        assert found.rules == (rows[0]["id"],), o
        reached.add(rows[0]["id"])
    assert reached == {row["id"] for row in TABLE["rules"]}


def test_the_steps_come_before_the_table_in_the_order_of_the_pack() -> None:
    hcc = Observation(25, None, "nonrim", "nonperipheral", "enhancing", "threshold")
    steps = {row["id"]: row for row in TABLE["steps"]}
    for value, (category, rule) in JUDGED.items():
        # a judgement ends the algorithm, whatever the features say
        o = Observation(**{**vars(hcc), "judgement": value, "aphe": "rim"})
        assert categorize(o, LIMITS).rules == (rule,)
        assert steps[rule]["category"] == category
        assert steps[rule]["when"] == {"nodule.judgement": [value]}
    for change, rule in (
        ({"aphe": "rim"}, "L-M-RIM"),
        ({"washout": "peripheral"}, "L-M-WASHOUT"),
        ({"targetoid": True}, "L-M-TARGETOID"),
    ):
        found = categorize(Observation(**{**vars(hcc), **change}), LIMITS)
        assert (found.category, found.rules) == ("LR-M", (rule,))
    # other signs of malignancy count only when LR-5 is not met
    assert categorize(Observation(**{**vars(hcc), "lrm_other": True}), LIMITS).category == "LR-5"
    small = {**vars(hcc), "size_mm": 8, "lrm_other": True}
    assert categorize(Observation(**small), LIMITS).rules == ("L-M-OTHER",)
    assert set(steps) == {rule for _, rule in JUDGED.values()} | {
        "L-M-RIM", "L-M-WASHOUT", "L-M-TARGETOID", "L-M-OTHER",
    }  # fmt: skip


@pytest.mark.parametrize(
    ("o", "missing"),
    [
        (Observation(), ("size_mm", "aphe", "washout", "capsule", "growth")),
        (Observation(15, None, "nonrim", "none", "none"), ("growth",)),
        (Observation(15, None, "nonrim", "none"), ("capsule", "growth")),
        # washout may still be peripheral, so it is asked even when the rest gives LR-5
        (Observation(25, None, "nonrim", None, "enhancing", "threshold"), ("washout",)),
    ],
)
def test_what_is_missing_is_named(o: Observation, missing: tuple[str, ...]) -> None:
    found = categorize(o, LIMITS)
    assert found.missing == missing and found.category is None


def test_a_feature_that_can_no_longer_change_the_category_is_not_asked_for() -> None:
    assert categorize(Observation(25, None, "nonrim", "nonperipheral"), LIMITS).category == "LR-5"
    # every way to fill in what is not known gives what was decided without it
    for size, aphe, washout in itertools.product(
        SIZES, ["none", "nonrim"], ["none", "nonperipheral"]
    ):
        for capsule, growth in ((None, None), ("none", None), (None, "none"), ("enhancing", None)):
            found = categorize(Observation(size, None, aphe, washout, capsule, growth), LIMITS)
            filled = {
                categorize(Observation(size, None, aphe, washout, c, g), LIMITS).category
                for c in ([capsule] if capsule else FEATURES[2])
                for g in ([growth] if growth else FEATURES[3])
            }
            assert ({found.category} == filled) if found.category else len(filled) > 1


@pytest.mark.parametrize(
    ("size", "choice", "kinds", "category", "notice"),
    [
        (15, "up", (True, False), "LR-4", None),
        (15, None, (True, False), "LR-3", Notice.ANCILLARY_UP_POSSIBLE),
        (15, "none", (True, False), "LR-3", None),
        (15, "up", (False, False), "LR-3", Notice.ANCILLARY_NOT_APPLIED),
        (15, "up", (True, True), "LR-3", Notice.ANCILLARY_NOT_APPLIED),
        (15, None, (True, True), "LR-3", None),
        (25, "up", (True, False), "LR-4", Notice.ANCILLARY_NOT_APPLIED),  # never to LR-5
        (25, None, (True, False), "LR-4", None),
        (15, "down", (False, True), "LR-2", None),
        (15, None, (False, True), "LR-3", Notice.ANCILLARY_DOWN_POSSIBLE),
    ],
)
def test_ancillary_features_move_one_step_only_when_chosen(
    size: float,
    choice: str | None,
    kinds: tuple[bool, bool],
    category: str,
    notice: Notice | None,
) -> None:
    o = Observation(
        size, None, "nonrim", "none", "none", "none", False, False, *kinds, ancillary_choice=choice
    )
    found = categorize(o, LIMITS)
    assert (found.category, found.notice) == (category, notice)


def test_lrm_and_tumour_in_vein_are_not_adjusted() -> None:
    for judgement in ("malignant_not_hcc", "tumor_in_vein", "not_categorizable"):
        o = Observation(judgement=judgement, favors_benign=True, ancillary_choice="down")
        assert categorize(o, LIMITS).category == JUDGED[judgement][0]


LR5 = {
    "status": "untreated", "size": {"long_mm": 25}, "aphe": "nonrim", "washout": "nonperipheral",
    "capsule": "enhancing", "growth": "none",
}  # fmt: skip
LR3 = {**LR5, "size": {"long_mm": 15}, "washout": "none", "capsule": "none"}


def run(
    *lesions: dict[str, Any], age: int | None = 60, **exam: Any
) -> tuple[dict[int, LesionResult], ExamResult]:
    """Assess observations given by key; exam fields with "__" for the dot."""
    values: dict[str, Any] = {"exam.risk": ["cirrhosis"]}
    values |= {key.replace("__", "."): value for key, value in exam.items()}
    for nid, read in enumerate(lesions, start=1):
        values |= {f"nodules.{nid}.{key}": value for key, value in read.items()}
    return assess(values, list(range(1, len(lesions) + 1)), EXAM_DATE, RULES, age)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"exam__risk": ["none"]}, Notice.NO_RISK),
        ({"exam__excluded_cause": "vascular"}, Notice.EXCLUDED_CAUSE),
        ({"age": 17}, Notice.UNDER_AGE),
    ],
)
def test_outside_its_population_there_is_no_category_and_a_reason(
    change: dict[str, Any], reason: Notice
) -> None:
    lesions, exam = run(LR5, **change)
    assert not exam.applicable and exam.notices == [reason]
    assert lesions[1].category is None and exam.computed_category is None


def test_age_18_and_an_unknown_age_are_inside_it() -> None:
    assert run(LR5, age=18)[1].applicable and run(LR5, age=None)[1].applicable


def test_risk_and_treatment_status_are_asked_before_any_category() -> None:
    lesions, exam = run({**LR5, "status": None}, exam__risk=None)
    assert lesions[1].missing == ["exam.risk", "nodules.1.status"]
    assert lesions[1].category is None and not exam.complete


def test_treated_and_proven_observations_are_described_and_hold_nothing_up() -> None:
    for status, notice in (("treated", Notice.TREATED), ("proven", Notice.PROVEN)):
        lesions, exam = run({"status": status}, LR3)
        assert lesions[1].category is None and lesions[1].notices == [notice]
        assert exam.complete and exam.computed_category == "LR-3"


def test_the_case_list_gets_the_observation_of_most_concern_once_all_are_known() -> None:
    lrm = {**LR5, "aphe": "rim"}
    assert run(LR3, lrm, LR5)[1].computed_category == "LR-5"
    assert run(LR3, lrm)[1].computed_category == "LR-M"
    tiv = {"status": "untreated", "judgement": "tumor_in_vein"}
    assert run(LR5, tiv)[1].computed_category == "LR-TIV"
    _, waiting = run(LR5, {**LR3, "growth": None})
    assert waiting.computed_category is None and waiting.missing == ["nodules.2.growth"]


def test_no_observation_needs_the_statement_and_has_its_own_management() -> None:
    assert run()[1].missing == ["liver.observation"]
    _, said = run(liver__observation="none")
    assert said.complete and said.computed_category is None
    assert said.management == TABLE["no_lesion"]["management"]
    assert run(liver__observation="present")[1].notices == [Notice.LESION_NOT_DESCRIBED]
    assert run(LR5, liver__observation="none")[1].notices == [Notice.LESION_CONTRADICTED]


def test_growth_reaches_the_threshold_at_half_more_within_six_months() -> None:
    def reading(now: float, prior: date | None) -> str | None:
        growth = measured_growth(now, 10, prior, EXAM_DATE, LIMITS)
        assert growth is not None
        return growth.reading(LIMITS)

    assert reading(15, date(2026, 7, 2)) == "threshold"
    assert reading(15, date(2026, 7, 1)) == "subthreshold"  # one day over six months
    assert reading(14.9, date(2026, 10, 1)) == "subthreshold"
    assert reading(10, date(2026, 10, 1)) == reading(8, None) == "none"
    assert reading(15, None) is None  # the interval decides
    assert reading(12, None) == "subthreshold"
    assert measured_growth(None, 10, None, EXAM_DATE, LIMITS) is None
    # the end of a month: six months after 31 August is the last day of February
    late = measured_growth(15, 10, date(2026, 8, 31), date(2027, 2, 28), LIMITS)
    assert late is not None and late.within_limit


def test_measured_growth_is_used_when_the_physician_says_nothing_of_it() -> None:
    silent = {**LR3, "growth": None, "prior_size": {"long_mm": 10}}
    lesions, _ = run(silent, exam__comparison_date="2026-10-02")
    assert lesions[1].category == "LR-5" and lesions[1].notices == []
    assert lesions[1].measures == {"growth_percent": 50.0, "growth_days": 92}
    # half more at an unknown interval is no answer: the growth is asked
    lesions, _ = run(silent)
    assert lesions[1].category is None and lesions[1].missing == ["nodules.1.growth"]


@pytest.mark.parametrize(
    ("said", "prior_mm", "category", "notices"),
    [
        ("none", 10, "LR-3", [Notice.GROWTH_MEASURED_ABOVE]),
        ("unclear", 10, "LR-3", [Notice.GROWTH_MEASURED_ABOVE]),
        ("threshold", 12, "LR-5", [Notice.GROWTH_MEASURED_BELOW]),
        ("threshold", 10, "LR-5", []),
        ("none", 14.6, "LR-3", []),  # no ancillary sign out of a difference in measuring
    ],
)
def test_the_growth_the_physician_says_wins_over_the_sizes_and_a_difference_is_reminded(
    said: str, prior_mm: float, category: str, notices: list[Notice]
) -> None:
    grown = {**LR3, "growth": said, "prior_size": {"long_mm": prior_mm}}
    lesions, _ = run(grown, exam__comparison_date="2026-10-02")
    assert (lesions[1].category, lesions[1].notices) == (category, notices)
    assert lesions[1].measures["growth_percent"] > 0  # what was measured is still shown


def test_growth_denied_by_the_physician_gives_no_ground_to_go_up() -> None:
    noise = {**LR3, "prior_size": {"long_mm": 14.6}, "ancillary_choice": "up"}
    lesions, _ = run(noise, exam__comparison_date="2026-10-02")
    assert lesions[1].category == "LR-3"
    assert lesions[1].notices == [Notice.ANCILLARY_NOT_APPLIED]


def test_signs_in_other_fields_count_as_ancillary() -> None:
    for change in ({"growth": "subthreshold"}, {"capsule": "nonenhancing"}):
        lesions, _ = run({**LR3, **change})
        assert lesions[1].notices == [Notice.ANCILLARY_UP_POSSIBLE]


def test_a_size_between_the_printed_columns_waits_for_review() -> None:
    sizes = {19: [], 19.5: ["P1"], 20: []}
    for size, review in sizes.items():
        assert run({**LR3, "size": {"long_mm": size}})[1].awaiting_review == review
    assert "P1" in {row["id"] for row in TABLE["awaiting_review"]}


def test_every_notice_has_a_text() -> None:
    assert set(NOTICE_TEXTS) == set(Notice)
    assert set(TABLE["warnings"]) == {Notice.GROWTH_MEASURED_ABOVE, Notice.GROWTH_MEASURED_BELOW}
