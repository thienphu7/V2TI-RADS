"""Which category a form pack's exam prints, and where its management comes from."""

from typing import Any

from app.domain.common.pack_result import finished
from app.forms.ontology import parse_pack_ontology
from app.schemas.findings import FieldState
from app.schemas.rads_result import ExamResult, LesionResult

ONTO = parse_pack_ontology(
    {
        "ontology_version": "0.1",
        "extraction_schema_version": "0.1",
        "standard": {"rules_version": "x", "source": "x"},
        "fields": {},
        "assessment": {
            "categories": [
                {"code": str(n), "rank": n, "name": "", "label": f"L{n}", "management": f"M{n}"}
                for n in range(1, 6)
            ]
        },
    }
)
EXAM = "impression.category"


def run(
    computed: str | None,
    *lesions: str | None,
    said: dict[str, str] | None = None,
    status: str = "confirmed",
    exam_category: bool = True,
    **exam: Any,
) -> tuple[Any, ...]:
    fields = {p: FieldState(path=p, value=v, status=status) for p, v in (said or {}).items()}
    scored = {n: LesionResult(category=c) for n, c in enumerate(lesions, start=1)}
    given = ExamResult(computed_category=computed, rules_version="x", **exam)
    out = finished(ONTO, fields, [*scored], scored, given, int, exam_category)
    return out.category, out.category_source, out.label, out.management


def test_the_computed_category_is_printed_with_the_management_of_the_pack() -> None:
    assert run("4", "4") == ("4", "computed", "L4", "M4")
    assert run(None, None) == (None, None, None, None)


def test_a_management_the_system_computed_is_kept_for_its_category_only() -> None:
    assert run("4", "4", management="own")[3] == "own"
    assert run("4", "4", said={EXAM: "4"}, management="own")[3] == "own"
    assert run("4", "4", said={EXAM: "5"}, management="own") == ("5", "physician", "L5", "M5")


def test_a_category_that_was_only_heard_changes_nothing() -> None:
    said = {EXAM: "5", "nodules.1.physician_category": "5"}
    assert run("4", "4", said=said, status="suggested") == ("4", "computed", "L4", "M4")


def test_a_lesion_the_physician_recategorized_moves_the_exam_with_it() -> None:
    first = {"nodules.1.physician_category": "2"}
    assert run("4", "4", "3", said=first)[0] == "3"
    assert run("3", "3", "3", said={"nodules.2.physician_category": "5"})[0] == "5"
    assert run("3", "3", "3", said=first, management="own")[3] == "own"  # still category 3
    # what raised the exam above its lesions still does
    assert run("5", "3", "2", said=first)[0] == "5"
    # nothing is computed while another lesion has no category
    assert run(None, "3", None, said=first)[0] is None
    assert run(None, None, said=first)[0] == "2"


def test_what_raised_the_exam_stands_while_a_lesion_is_incomplete() -> None:
    # peritoneal nodules: 5 whatever the lesion without a category turns out to be
    first = {"nodules.1.physician_category": "4"}
    assert run("5", "3", None, said=first, management="own")[::3] == ("5", "own")
    assert run("5", None, None, said=first)[0] == "5"
    # also when the physician categorized every lesion and code none
    assert run("5", None, said=first)[0] == "5"


def test_a_raised_exam_below_what_the_physician_said_waits_for_the_open_lesion() -> None:
    first = {"nodules.1.physician_category": "5"}
    assert run("4", "3", None, said=first)[0] is None
    assert run("4", "3", "2", said=first)[0] == "5"
    assert run("1", None, None, said=first)[0] is None


def test_outside_the_standard_there_is_no_category() -> None:
    assert run(None, None, said={EXAM: "5"}, applicable=False)[0] is None


def test_without_a_category_of_the_exam_only_the_case_list_has_one() -> None:
    assert run("4", "4", exam_category=False) == ("4", "computed", None, None)
    assert run(None, exam_category=False, management="again")[3] == "again"
