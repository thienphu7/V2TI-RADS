"""The ``report`` block of a pack ontology: what the printed report looks like (ADR 0017).

It holds wording and order, never a condition on a category.
"""

from pydantic import BaseModel, ConfigDict, ValidationError

from app.domain.common.registry import LESION_PREFIX
from app.forms.ontology import PackOntology, PackOntologyError

# printed from the order, not from a field
CLINICAL_DIAGNOSIS = "exam.clinical_diagnosis"


class _Strict(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PackSection(_Strict):
    """One organ section: its fields in print order, and the sentence for "nothing abnormal"."""

    title: str
    normal: str | None = None
    fields: tuple[str, ...]
    # which lesions lie here (``nodule.side: [right]``): with one, no normal sentence is printed
    lesions: dict[str, tuple[str, ...]] = {}
    # values of the same fields that leave it open ("midline", "uncertain")
    lesions_unsure: dict[str, tuple[str, ...]] = {}
    # exam values that leave this organ out (``exam.side: [left]``, ``uterus.status: [absent]``):
    # no normal sentence, no question
    not_examined: dict[str, tuple[str, ...]] = {}
    # values said elsewhere, of the exam or of any lesion, that the normal sentence would speak
    # against (``nodule.judgement: [tumor_in_vein]``): the report asks instead of printing it
    no_default: dict[str, tuple[str, ...]] = {}


class PackTechnique(_Strict):
    """Dictated values that contradict the default technique, and how their line begins."""

    values: tuple[str, ...]
    lead: str


class PackConclusion(_Strict):
    """The conclusion. ``statement`` is the field that says whether there is a lesion at all."""

    none: str
    statement: str | None = None
    lesion: tuple[str, ...] = ()  # fields that tell one lesion from another
    exam: bool = True  # False: the standard gives a category to each lesion only
    category: str = "{name} {code}"


class PackReport(_Strict):
    """The report of a form."""

    lesion_name: str
    sections: dict[str, PackSection]
    lesion_lines: tuple[tuple[str, ...], ...]
    technique: tuple[str, ...] = ()
    # with one of these values ``technique_default`` is not printed, only what was said
    technique_instead: dict[str, PackTechnique] = {}
    conclusion: PackConclusion

    def placed(self) -> list[str]:
        """Every field that has a place of its own."""
        fields = [f for s in self.sections.values() for f in s.fields]
        return [*self.technique, *fields, *(f for line in self.lesion_lines for f in line)]

    def history(self, onto: PackOntology) -> list[str]:
        """Exam fields without a place: printed together before the first section."""
        rest = {*self.placed(), CLINICAL_DIAGNOSIS, self.conclusion.statement}
        return [key for key in onto.fields if key.startswith("exam.") and key not in rest]


def pack_report(onto: PackOntology) -> PackReport:
    """The report of a pack; an incomplete one stops the start instead of losing a finding later."""
    try:
        report = PackReport.model_validate((onto.model_extra or {}).get("report"))
    except ValidationError as exc:
        raise PackOntologyError(f"Report of the pack is invalid: {exc}") from exc
    placed, end = report.placed(), report.conclusion
    if twice := {key for key in placed if placed.count(key) > 1}:
        raise PackOntologyError(f"Fields printed twice: {sorted(twice)}")
    named = {CLINICAL_DIAGNOSIS, *placed, *end.lesion, *([end.statement] if end.statement else [])}
    if unknown := named - set(onto.fields):
        raise PackOntologyError(f"Report names unknown fields: {sorted(unknown)}")
    for key, section in report.sections.items():
        for what, of_lesion, conditions in (
            ("place of a lesion", True, section.lesions),
            ("place of a lesion", True, section.lesions_unsure),
            ("exam", False, section.not_examined),
        ):
            for where, values in conditions.items():
                known = onto.values_of(where) if where in onto.fields else {}
                fits = where.startswith(LESION_PREFIX) is of_lesion
                if not fits or not values or set(values) - set(known):
                    raise PackOntologyError(f"Section {key}: unknown {what}: {where}")
        for where, values in section.no_default.items():
            known = onto.values_of(where) if where in onto.fields else {}
            if not values or set(values) - set(known):
                raise PackOntologyError(
                    f"Section {key}: unknown value against the default: {where}"
                )
        if extra := set(section.lesions_unsure) - set(section.lesions):
            raise PackOntologyError(f"Section {key}: unknown place of a lesion: {sorted(extra)}")
    for where, instead in report.technique_instead.items():
        known = onto.values_of(where) if where in report.technique else {}
        if not instead.values or set(instead.values) - set(known):
            raise PackOntologyError(f"Unknown technique: {where}")
    own = {LESION_PREFIX + "physician_category", CLINICAL_DIAGNOSIS}
    rest = set(onto.fields) - named - set(report.history(onto)) - own
    if lost := {key for key in rest if not key.startswith("impression.")}:
        raise PackOntologyError(f"Fields the report never prints: {sorted(lost)}")
    return report
