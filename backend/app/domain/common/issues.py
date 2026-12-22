"""Reminders any report can get, whatever its form."""

from collections.abc import Mapping, Sequence

from app.messages.vi import MSG, NODULE_LABEL, NON_MASS_LABEL
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldStatus


def _issue(code: str, severity: Severity, field: str | None, **kw: str) -> Issue:
    return Issue(code=code, severity=severity, field=field, message=MSG[code].format(**kw))


def nodule_label(index: int, non_mass: bool = False) -> str:
    """Display name ("Nốt 2", "Vùng không tạo khối 1")."""
    return (NON_MASS_LABEL if non_mass else NODULE_LABEL).format(index=index)


def report_issues(
    fields: Mapping[str, FieldState],
    clinical_diagnosis: str,
    stale_sections: Sequence[str],
    section_titles: Mapping[str, str],
    defaults_in_use: Sequence[str],
    default_labels: Mapping[str, str],
) -> list[Issue]:
    """The reminders every report gets, whatever its form (same codes for all)."""
    issues: list[Issue] = []
    if not clinical_diagnosis.strip():
        issues.append(_issue("DIAGNOSIS_MISSING", Severity.INFO, "section.diagnosis"))
    for key in stale_sections:
        issues.append(
            _issue(
                "SECTION_EDITED_STALE",
                Severity.WARNING,
                f"section.{key}",
                section=section_titles.get(key, key),
            )
        )
    if defaults_in_use:
        items = ", ".join(default_labels.get(k, k) for k in defaults_in_use)
        issues.append(_issue("DEFAULTS_UNCONFIRMED", Severity.INFO, "defaults", items=items))
    suggested = [s for s in fields.values() if s.status is FieldStatus.SUGGESTED]
    if suggested:
        issues.append(
            _issue(
                "SUGGESTIONS_UNCONFIRMED", Severity.INFO, "suggestions", count=str(len(suggested))
            )
        )
    return issues


def orphaned_override_issue(path: str, feature: str, value: str) -> Issue:
    """Reminder that a physician value no longer applies because its nodule was not found.

    The sentence that introduced the nodule was edited or deleted, so the value is kept but
    used for no nodule (it is never moved to another one). A warning, not an error: the
    report stays signable and the physician can re-enter the value on the right nodule.
    """
    return _issue("OVERRIDE_ORPHANED", Severity.WARNING, path, feature=feature, value=value)


def draft_form_issue(form_id: str, version: str) -> Issue:
    """Signing under a draft pack is refused on hospital deployments (owner decision 7)."""
    return _issue("FORM_DRAFT", Severity.ERROR, None, form=form_id, version=version)
