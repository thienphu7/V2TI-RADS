"""Field values of a Lung-RADS report -> engine input -> category, recommendation and checks."""

from datetime import date

from app.domain.lungrads.assess import assess_exam
from app.domain.lungrads.checks import lung_issues
from app.domain.lungrads.inputs import age_at, exam_input, parse_date
from app.domain.lungrads.models import Attenuation, Comparison, Lesion
from app.domain.lungrads.view import lung_view
from app.forms import LUNGRADS_FORM_ID, pack_ontology
from app.schemas.assessment import Severity
from app.schemas.findings import FieldState, FieldStatus, FieldValue
from app.services.rads.lungrads import LungRadsSystem

LUNG = LungRadsSystem.load("data/forms")
ONTO = pack_ontology("data/forms", LUNGRADS_FORM_ID)[0]
CATEGORIES = {c.code: c for c in ONTO.categories()}
EXAM_DATE = date(2026, 12, 1)


def state(values: dict[str, FieldValue], confirmed: tuple[str, ...] = ()) -> dict[str, FieldState]:
    return {
        path: FieldState(
            path=path,
            value=value,
            status=FieldStatus.CONFIRMED if path in confirmed else FieldStatus.SUGGESTED,
        )
        for path, value in values.items()
    }


def baseline_solid(size: dict[str, float], **extra: FieldValue) -> dict[str, FieldValue]:
    return {
        "exam.comparison": "none",
        "lungs.nodule_count": "single",
        "nodules.1.attenuation": "solid",
        "nodules.1.size": size,
        **extra,
    }


def run(values: dict[str, FieldValue], confirmed: tuple[str, ...] = (), ids=(1,)):
    fields = state(values, confirmed)
    exam = exam_input(fields, list(ids), EXAM_DATE, date(1960, 5, 1))
    assessment = assess_exam(exam, LUNG.rules)
    result = lung_view(assessment, fields, list(ids), CATEGORIES, LUNG.rules, EXAM_DATE)
    issues = lung_issues(assessment, result, fields, [(i, f"Nốt {i}") for i in ids], ONTO)
    return exam, result, issues


def codes(issues) -> list[str]:
    return [i.code for i in issues]


def test_values_become_the_engine_input() -> None:
    exam, _, _ = run(baseline_solid({"long_mm": 7.0, "short_mm": 9.0}))
    assert exam.comparison is Comparison.NONE
    assert exam.age == 66 and exam.exam_date == EXAM_DATE
    (nodule,) = exam.nodules
    assert nodule.id == "1" and nodule.attenuation is Attenuation.SOLID
    assert (nodule.size.long_mm, nodule.size.short_mm) == (9.0, 7.0)  # axes sorted


def test_unusable_values_are_left_out_not_failed() -> None:
    exam, _, _ = run(
        baseline_solid({"long_mm": 0, "short_mm": None}, **{"nodules.1.margin": "wavy"})
    )
    assert exam.nodules[0].size is None and exam.nodules[0].margin is None


def test_airway_and_cyst_are_one_lesion_each() -> None:
    exam, result, _ = run(
        {
            "lungs.nodule_count": "none",
            "airway.nodule": "segmental_or_proximal",
            "airway.evolution": "baseline",
            "cyst.type": "thin_walled",
        },
        ids=(),
    )
    assert [n.lesion for n in exam.nodules] == [Lesion.AIRWAY, Lesion.CYST]
    assert result.exam.category == "4A"
    assert result.nodules == {}


def test_a_baseline_8mm_solid_nodule_is_4a_with_the_ontology_management() -> None:
    _, result, issues = run(baseline_solid({"long_mm": 9.0, "short_mm": 7.0}))
    view = result.exam
    assert (view.category, view.computed_category, view.category_source) == ("4A", "4A", "computed")
    assert view.complete and view.recommendation == "ldct_3m"
    assert view.recommendation_text.startswith("CLVT liều thấp sau 3 tháng")
    assert (view.follow_up.months_min, view.follow_up.earliest) == (3, date(2027, 3, 1))
    nodule = result.nodules[1]
    assert (nodule.category, nodule.mean_diameter_mm, nodule.complete) == ("4A", 8.0, True)
    assert "N4A-SOLID-BASELINE" in nodule.rules
    assert not [i for i in issues if i.severity is Severity.ERROR]


def test_missing_inputs_are_listed_by_path_and_never_block() -> None:
    _, result, issues = run({"exam.comparison": "available", "nodules.1.size": {"long_mm": 5.0}})
    assert not result.exam.complete
    assert "nodules.1.attenuation" in result.exam.missing
    assert "nodules.1.evolution" in result.exam.missing  # a prior exam exists: not assumed
    assert "LUNGRADS_INCOMPLETE" in codes(issues)
    assert not [i for i in issues if i.severity is Severity.ERROR]


def test_an_empty_report_is_not_called_category_1() -> None:
    _, result, _ = run({}, ids=())
    assert not result.exam.complete
    assert result.exam.missing == ["lungs.nodule_count"]


def test_a_heard_category_that_differs_from_a_complete_one_blocks_signing() -> None:
    values = baseline_solid({"long_mm": 9.0, "short_mm": 7.0}, **{"impression.category": "3"})
    _, result, issues = run(values)
    assert result.exam.category == "4A"  # a heard category is only compared
    blocking = [i for i in issues if i.severity is Severity.ERROR]
    assert [i.code for i in blocking] == ["LUNGRADS_MISMATCH"]
    assert blocking[0].field == "impression.category"


def test_a_confirmed_category_is_printed_with_its_own_recommendation() -> None:
    values = baseline_solid({"long_mm": 9.0, "short_mm": 7.0}, **{"impression.category": "3"})
    _, result, issues = run(values, confirmed=("impression.category",))
    view = result.exam
    assert (view.category, view.computed_category, view.category_source) == ("3", "4A", "physician")
    assert view.recommendation == "ldct_6m" and view.follow_up.months_min == 6
    assert view.recommendation_text == "CLVT liều thấp sau 6 tháng."
    assert "LUNGRADS_PHYSICIAN_CATEGORY" in codes(issues)
    assert not [i for i in issues if i.severity is Severity.ERROR]


def test_a_heard_category_on_an_incomplete_exam_only_warns() -> None:
    _, _, issues = run({"impression.category": "2", "nodules.1.attenuation": "solid"})
    assert "LUNGRADS_MISMATCH_PROVISIONAL" in codes(issues)
    assert not [i for i in issues if i.severity is Severity.ERROR]


def test_infection_and_s_are_suggestions_only() -> None:
    values = baseline_solid(
        {"long_mm": 4.0, "short_mm": 3.0},
        **{"lungs.other_findings": ["infection"], "coronary.calcification": "severe"},
    )
    _, result, issues = run(values)
    view = result.exam
    assert view.category == "2" and view.suggest_0 and view.zero_reasons == ["infection"]
    assert view.suggest_s and not view.s and view.s_reasons == ["coronary.calcification"]
    assert {"LUNGRADS_SUGGEST_0", "LUNGRADS_SUGGEST_S"} <= set(codes(issues))


def test_s_set_by_the_physician_is_not_suggested_again() -> None:
    values = baseline_solid(
        {"long_mm": 4.0, "short_mm": 3.0},
        **{"coronary.calcification": "severe", "incidental.significant": True},
    )
    _, result, issues = run(values)
    assert result.exam.s and not result.exam.suggest_s
    assert "LUNGRADS_SUGGEST_S" not in codes(issues)


def test_a_known_lung_cancer_gets_no_category() -> None:
    _, result, issues = run({"exam.known_lung_cancer": True}, ids=())
    view = result.exam
    assert not view.applicable and view.category is None and view.category_source is None
    assert "LUNGRADS_NOT_APPLICABLE" in codes(issues)


def test_ontology_constraints_remind_but_never_block() -> None:
    values = baseline_solid({"long_mm": 4.0}, **{"nodules.1.evolution": "growing"})
    _, _, issues = run(values)
    hit = next(i for i in issues if i.code == "EVOLUTION_WITHOUT_PRIOR")
    assert hit.severity is Severity.WARNING  # "error" in the ontology, capped (decision 4)
    assert hit.field == "nodules.1.evolution" and hit.message.startswith("Nốt 1:")


def test_dates_and_ages() -> None:
    assert parse_date("2025-11-03") == date(2025, 11, 3)
    assert parse_date("03/11/2025") == date(2025, 11, 3)
    assert parse_date("tháng trước") is None
    assert age_at(date(1960, 12, 2), EXAM_DATE) == 65
    assert age_at(None, EXAM_DATE) is None
