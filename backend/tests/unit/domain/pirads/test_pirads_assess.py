"""PI-RADS v2.1 against the rule rows of its pack: every cell of the tables, and what is missing."""

import itertools
from typing import Any

import pytest

from app.domain.pirads.assess import Notice, Scores, assess, categorize, index_order
from app.forms import pack_ontology
from app.messages.pirads import NOTICE_TEXTS
from app.schemas.rads_result import ExamResult, LesionResult

ONTO, RAW = pack_ontology("data/forms", "pirads-2-1")
ROWS = [*RAW["assessment"]["rules"], *RAW["assessment"]["no_category"]]
SCORES = ["1", "2", "3", "4", "5", "x"]
DCE = ["negative", "positive", "x"]


def rows_that_hold(s: Scores) -> list[dict[str, Any]]:
    """Rows of the pack for these scores."""
    return [
        row
        for row in ROWS
        if row.get("criteria", "any") in ("any", s.criteria)
        and all(getattr(s, key.split(".")[1]) in allowed for key, allowed in row["when"].items())
    ]


def run(ids: dict[int, dict[str, Any]], **exam: Any) -> tuple[dict[int, LesionResult], ExamResult]:
    """Assess lesions given by key; exam fields with "__" for the dot."""
    values = {key.replace("__", "."): value for key, value in exam.items()}
    values |= {
        f"nodules.{n}.{key}": value for n, read in ids.items() for key, value in read.items()
    }
    factor = RAW["thresholds"]["volume_factor"]
    return assess(values, list(ids), ONTO.standard.rules_version, factor)


PZ4 = {"zone": "peripheral", "t2w": "4", "dwi": "4", "dce": "positive"}


@pytest.mark.parametrize("criteria", ["peripheral", "transition"])
def test_every_combination_gives_the_category_and_id_of_the_one_row_that_holds(
    criteria: str,
) -> None:
    for t2w, dwi, dce in itertools.product(SCORES, SCORES, DCE):
        scores = Scores(criteria, None, t2w, dwi, dce)
        found, rows = categorize(scores), rows_that_hold(scores)
        assert [found.rule] == ([r["id"] for r in rows] or [None]), scores
        assert found.category == (rows[0].get("category") if rows else None), scores
        # no row: the T2W score the table needs could not be given
        assert bool(rows) or found.notice is Notice.T2W_NOT_EVALUABLE, scores


def test_every_row_of_the_pack_is_reached() -> None:
    zones = ["peripheral", "transition"]
    every = itertools.product(zones, SCORES, SCORES, DCE)
    found = {categorize(Scores(z, None, t, w, c)).rule for z, t, w, c in every}
    assert found - {None} == {row["id"] for row in ROWS}


@pytest.mark.parametrize(
    ("read", "missing"),
    [
        ({}, ["zone"]),
        ({"zone": "central"}, ["scored_as"]),
        ({"zone": "peripheral"}, ["dwi"]),
        ({"zone": "peripheral", "dwi": "3"}, ["dce"]),
        ({"zone": "transition"}, ["t2w", "dwi"]),
        ({"zone": "transition", "t2w": "4"}, ["dwi"]),
        ({"zone": "peripheral", "dwi": "x"}, ["t2w", "dce"]),
    ],
)
def test_what_is_missing_is_named_and_nothing_is_guessed(
    read: dict[str, str], missing: list[str]
) -> None:
    lesions, exam = run({1: read})
    assert lesions[1].missing == exam.missing == [f"nodules.1.{key}" for key in missing]
    assert lesions[1].category is None and exam.computed_category is None and not exam.complete


def test_scores_the_table_does_not_read_are_not_asked_for() -> None:
    lesions, exam = run({1: {"zone": "peripheral", "dwi": "4"}})
    assert lesions[1].category == exam.computed_category == "4" and exam.complete


def test_the_exam_waits_for_every_lesion_and_then_has_the_highest() -> None:
    _, waiting = run({1: PZ4, 2: {"zone": "peripheral"}})
    assert waiting.computed_category is None and waiting.missing == ["nodules.2.dwi"]
    _, exam = run({1: {"zone": "peripheral", "dwi": "2"}, 2: PZ4})
    assert exam.computed_category == "4" and exam.rules == ["PZ-4"] and exam.complete


def test_no_lesion_is_category_1_only_when_the_physician_says_so() -> None:
    _, silent = run({})
    assert silent.computed_category is None and silent.missing == ["prostate.suspicious_lesion"]
    _, said = run({}, prostate__suspicious_lesion="none")
    assert said.computed_category == "1" and said.complete
    _, present = run({}, prostate__suspicious_lesion="present")
    assert present.computed_category is None and present.notices == [Notice.LESION_NOT_DESCRIBED]
    _, both = run({1: PZ4}, prostate__suspicious_lesion="none")
    assert both.computed_category == "4" and both.notices == [Notice.LESION_CONTRADICTED]


def test_without_contrast_a_score_3_stays_3() -> None:
    _, exam = run({1: {"zone": "peripheral", "dwi": "3"}}, exam__protocol="bpmri")
    assert exam.computed_category == "3" and exam.rules == ["PZ-3-NO-DCE"]
    # what the physician read is never replaced
    _, said = run(
        {1: {"zone": "peripheral", "dwi": "3", "dce": "positive"}}, exam__protocol="bpmri"
    )
    assert said.computed_category == "4"


def test_without_dwi_and_dce_there_is_no_category() -> None:
    lesions, exam = run({1: {"zone": "peripheral", "t2w": "5", "dwi": "x", "dce": "x"}})
    assert lesions[1].rules == ["STAGING-ONLY"] and not exam.complete
    assert exam.computed_category is None and exam.notices == [Notice.STAGING_ONLY]


def test_after_treatment_the_standard_does_not_apply() -> None:
    lesions, exam = run({1: PZ4}, exam__prior_treatment=True)
    assert not exam.applicable and exam.computed_category is None and lesions[1].category is None
    assert run({1: PZ4}, exam__prior_treatment=False)[1].applicable


def test_other_zones_use_the_criteria_the_physician_names() -> None:
    read = {"scored_as": "transition", "t2w": "3", "dwi": "5"}
    _, stroma = run({1: {"zone": "anterior_stroma", **read}})
    assert stroma.computed_category == "4" and stroma.awaiting_review == []
    _, central = run({1: {"zone": "central", **read}})
    assert central.computed_category == "4" and central.awaiting_review == ["P1"]
    assert "P1" in {row["id"] for row in RAW["assessment"]["awaiting_review"]}
    # for a zone with its own table, a contradicting value changes nothing
    _, own = run({1: {"zone": "peripheral", **read}})
    assert own.rules == ["PZ-5"]


def test_the_index_lesion_is_first_by_category_then_extension_then_size() -> None:
    read = {
        1: {"zone": "peripheral", "dwi": "4", "size": {"long_mm": 14}},
        2: {"zone": "peripheral", "dwi": "4", "size": {"long_mm": 9}, "epe": "definite"},
        3: {"zone": "peripheral", "dwi": "5", "size": {"long_mm": 16}},
        4: {"zone": "peripheral", "dwi": "4", "size": {"long_mm": 8, "short_mm": 15}},
    }
    values = {f"nodules.{n}.{k}": v for n, r in read.items() for k, v in r.items()}
    assert index_order(values, list(read), run(read)[0]) == [3, 2, 4, 1]


def test_more_than_four_lesions_is_a_notice_only() -> None:
    _, four = run(dict.fromkeys(range(1, 5), PZ4))
    _, five = run(dict.fromkeys(range(1, 6), PZ4))
    assert four.notices == [] and five.notices == [Notice.MORE_THAN_FOUR]
    assert five.computed_category == "4"


def test_volume_and_psa_density_need_every_input() -> None:
    size = {"ap_mm": 30, "height_mm": 40, "width_mm": 50}
    assert run({}, prostate__size=size)[1].measures == {"prostate.volume_ml": 31.2}
    both = run({}, prostate__size=size, exam__psa_ng_ml=6.24)[1].measures
    assert both == {"prostate.volume_ml": 31.2, "prostate.psa_density": 0.2}
    assert run({}, prostate__size={**size, "ap_mm": None}, exam__psa_ng_ml=6)[1].measures == {}
    # what the physician read is used, and not computed again
    read = run({}, prostate__size=size, prostate__volume_ml=40, exam__psa_ng_ml=6)[1].measures
    assert read == {"prostate.psa_density": 0.15}
    done = run({}, prostate__volume_ml=40, exam__psa_ng_ml=6, prostate__psa_density=0.2)[1]
    assert done.measures == {}


def test_every_notice_has_a_text() -> None:
    assert set(NOTICE_TEXTS) == set(Notice)
