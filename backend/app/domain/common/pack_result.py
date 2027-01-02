"""The printed category of a form pack's result: the physician's once confirmed (ADR 0017)."""

from collections.abc import Callable, Mapping, Sequence

from app.domain.common.pack_report import EXAM_CATEGORY, LESION_CATEGORY
from app.forms.ontology import PackOntology
from app.schemas.findings import FieldState, FieldStatus
from app.schemas.rads_result import ExamResult, LesionResult


def _confirmed(fields: Mapping[str, FieldState], path: str) -> str | None:
    st = fields.get(path)
    mine = st is not None and st.status is FieldStatus.CONFIRMED and isinstance(st.value, str)
    return str(st.value) if mine and st else None


def _from_lesions(
    fields: Mapping[str, FieldState],
    ids: Sequence[int],
    lesions: Mapping[int, LesionResult],
    exam: ExamResult,
    rank: Callable[[str], int],
) -> ExamResult:
    """The exam computed anew where the physician confirmed another category for a lesion.

    Else the conclusion would say "lesion 1: 5" and "exam: 4". What raised the exam above its
    lesions (ascites) still does. While a lesion has no category nothing else is computed: the
    exam keeps the category it was raised to, unless the physician's for a lesion is higher.
    """
    said = {nid: _confirmed(fields, f"nodules.{nid}.{LESION_CATEGORY}") for nid in ids}
    if all(said[nid] in (None, lesions[nid].category) for nid in ids):
        return exam
    effective = [said[nid] or lesions[nid].category for nid in ids]
    known = [code for code in effective if code]
    computed = [rank(r.category) for r in lesions.values() if r.category]
    above = exam.computed_category
    raised = above is not None and rank(above) > max(computed, default=-1)
    if above and raised:
        known.append(above)
    category: str | None = max(known, key=rank)
    if None in effective and not (raised and category == above):
        category = None
    if category == exam.computed_category:
        return exam
    return exam.model_copy(update={"computed_category": category, "management": None, "rules": []})


def finished(
    onto: PackOntology,
    fields: Mapping[str, FieldState],
    ids: Sequence[int],
    lesions: Mapping[int, LesionResult],
    exam: ExamResult,
    rank: Callable[[str], int],
    exam_category: bool = True,
) -> ExamResult:
    """The exam with its printed category, label and management.

    ``exam_category`` False: the standard gives a category to each lesion only. The exam's is then
    for the case list; its label and management belong to the lesion.

    ``management`` a system set (it depends on more than the category) is kept for the category it
    was computed for; else it is the category's own in the pack.
    """
    if not exam.applicable:
        return exam
    exam = _from_lesions(fields, ids, lesions, exam, rank)
    said = _confirmed(fields, EXAM_CATEGORY)
    category = said or exam.computed_category
    row = next((c for c in onto.categories() if exam_category and c.code == category), None)
    kept = exam.management if category == exam.computed_category else None
    of_category = " ".join(row.management.split()) if row else ""
    return exam.model_copy(
        update={
            "category": category,
            "category_source": ("physician" if said else "computed") if category else None,
            "label": row.label if row else None,
            "management": kept or of_category or None,
        }
    )
