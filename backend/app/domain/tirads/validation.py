"""Completeness and consistency checks on the report data.

Checks only look at what the physician dictated, typed or confirmed. A missing item means
the report does not say it yet, never that the image lacks it.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from app.domain.common.fields import decided
from app.domain.tirads.scoring import CATEGORIES, missing_labels
from app.forms.tirads import get_ontology
from app.messages.tirads import (
    COMPUTED_LEVEL_UNKNOWN,
    FIELD_LABELS,
    FLAG_SAID,
    LEVEL_WITH_POINTS,
    LOBE_LABEL,
    MSG,
    OPTION_LABELS,
    SIDE_LABELS,
)
from app.schemas.assessment import Issue, NoduleAssessment, Severity, TrStatus
from app.schemas.findings import FieldState, FieldStatus, Suggestion

_DEFAULT_ORDER = (
    "parenchyma",
    "vascularity",
    "mobility",
    "isthmus",
    "lymph.right",
    "lymph.left",
    "conclusion_normal",
    "conclusion_lymph",
    "postop_bed",
)


def _issue(code: str, severity: Severity, field: str | None, **kw: str) -> Issue:
    return Issue(code=code, severity=severity, field=field, message=MSG[code].format(**kw))


def _value_label(key: str, value: object) -> str:
    options = OPTION_LABELS.get(key, {})
    if isinstance(value, list):
        return ", ".join(options.get(str(v), str(v)) for v in value)
    if isinstance(value, dict):
        return " x ".join(f"{v:g}" for v in value.values() if v is not None) + " mm"
    if isinstance(value, float):
        return f"{value:g} mm"
    return options.get(str(value), str(value))


def disagreement_issues(
    fields: Mapping[str, FieldState], prefix: str, where: str = ""
) -> list[Issue]:
    """Fields under ``prefix`` that the rules and the SLM read differently, not yet chosen.

    Neither reading wins silently: the physician picks one (ADR: rules + SLM disagreement).
    """
    issues: list[Issue] = []
    for path, st in fields.items():
        if not path.startswith(prefix) or st.status is not FieldStatus.SUGGESTED:
            continue
        if st.alternative is None or st.evidence is None:
            continue
        key = f"nodule.{path.split('.', 2)[2]}" if path.startswith("nodules.") else path
        if path.startswith("lymph."):
            key = f"lymph.{path.rsplit('.', 1)[1]}"
        mine, other = _value_label(key, st.value), _value_label(key, st.alternative)
        rules, slm = (other, mine) if st.evidence.source == "slm" else (mine, other)
        issues.append(
            _issue(
                "SOURCES_DISAGREE",
                Severity.WARNING,
                path,
                where=where,
                feature=FIELD_LABELS.get(key, key),
                rules=rules,
                slm=slm,
            )
        )
    return issues


def denied_issues(
    denied: Mapping[str, Suggestion], fields: Mapping[str, FieldState], names: Mapping[int, str]
) -> list[Issue]:
    """A reminder per LLM value left out because the dictation denies it, until it is decided."""
    issues: list[Issue] = []
    for path, held in denied.items():
        if (state := fields.get(path)) is None or decided(state):
            continue
        _, nid, name = path.split(".", 2)
        key = f"nodule.{name}"
        value = FLAG_SAID if held.value is True else _value_label(key, held.value)
        issues.append(
            _issue(
                "DENIED_FINDING",
                Severity.WARNING,
                path,
                where=f"{names[int(nid)]}: " if int(nid) in names else "",
                feature=FIELD_LABELS.get(key, key),
                value=value,
                quote=held.evidence.quote,
            )
        )
    return issues


_NON_MASS_REQUIRED = ("segment", "size", "definition", "margin")
_ONTOLOGY = get_ontology()
_EXEMPT = _ONTOLOGY.scoring.exempt_compositions.values
# nodule fields a constraint can look at
_CONSTRAINT_FIELDS = sorted({f for c in _ONTOLOGY.constraints for f in (*c.if_, *c.forbid)})


def check_nodule(
    nid: int, name: str, fields: Mapping[str, FieldState], assessment: NoduleAssessment
) -> list[Issue]:
    """Issues for one nodule or non-mass lesion."""
    p = f"nodules.{nid}."
    issues: list[Issue] = []

    def value(key: str) -> object:
        st = fields.get(p + key)
        return st.value if st else None

    if value("lobe") is None:
        issues.append(_issue("LOCATION_MISSING", Severity.WARNING, p + "lobe", nodule=name))
    if assessment.tr_status is TrStatus.NOT_SCORED:
        missing = [k for k in _NON_MASS_REQUIRED if value(k) is None]
        if missing:
            labels = ", ".join(FIELD_LABELS[f"nodule.{k}"].lower() for k in missing)
            issues.append(
                _issue(
                    "NON_MASS_INCOMPLETE",
                    Severity.WARNING,
                    p + missing[0],
                    nodule=name,
                    features=labels,
                )
            )
        return issues
    if value("segment") is None:
        issues.append(_issue("SEGMENT_MISSING", Severity.WARNING, p + "segment", nodule=name))
    if "size" in assessment.missing_features:
        issues.append(_issue("SIZE_MISSING", Severity.WARNING, p + "size", nodule=name))
    for cat in assessment.missing_features:
        if cat == "size":
            continue
        st = fields.get(p + cat)
        label = FIELD_LABELS[f"nodule.{cat}"]
        if st is not None and st.status is FieldStatus.UNKNOWN:
            issues.append(
                _issue("MARKED_UNKNOWN", Severity.INFO, p + cat, nodule=name, feature=label)
            )
        else:
            issues.append(
                _issue("MISSING_FEATURE", Severity.WARNING, p + cat, nodule=name, feature=label)
            )
    issues += _inference_issues(p, name, fields)
    issues += disagreement_issues(fields, p, f"{name}: ")
    if assessment.defaulted_features:
        issues.append(
            _issue(
                "DEFAULTED_FEATURES",
                Severity.INFO,
                p + assessment.defaulted_features[0],
                nodule=name,
                features=missing_labels(assessment.defaulted_features),
            )
        )
    by_points = assessment.level_source == "points"
    if by_points and assessment.tr_status is TrStatus.COMPLETE and assessment.points.total == 1:
        issues.append(_issue("ONE_POINT", Severity.WARNING, p + "composition", nodule=name))
    stated = value("physician_tirads")
    computed = assessment.tr_level
    if not by_points:
        # the physician's confirmed level is reported; say so when the points disagree
        if assessment.computed_level != assessment.tr_level:
            total = assessment.points.total
            issues.append(
                _issue(
                    "TR_PHYSICIAN_LEVEL",
                    Severity.WARNING,
                    p + "physician_tirads",
                    nodule=name,
                    stated=str(assessment.tr_level),
                    computed=(
                        LEVEL_WITH_POINTS.format(level=assessment.computed_level, points=total)
                        if assessment.computed_level and total is not None
                        else COMPUTED_LEVEL_UNKNOWN
                    ),
                )
            )
    elif isinstance(stated, str) and computed is not None and stated != computed:
        if assessment.tr_status is TrStatus.COMPLETE:
            issues.append(
                _issue(
                    "TR_MISMATCH",
                    Severity.ERROR,
                    p + "physician_tirads",
                    nodule=name,
                    stated=stated,
                    computed=computed,
                    points=str(assessment.points.total),
                )
            )
        else:
            missing = [m for m in assessment.missing_features if m != "size"]
            issues.append(
                _issue(
                    "TR_MISMATCH_PROVISIONAL",
                    Severity.WARNING,
                    p + "physician_tirads",
                    nodule=name,
                    stated=stated,
                    computed=computed,
                    features=missing_labels(missing),
                )
            )
    issues += _constraint_issues(p, name, fields)
    if value("foci_unspecified") and value("echogenic_foci") is None:
        issues.append(
            _issue("FOCI_TYPE_UNSPECIFIED", Severity.WARNING, p + "echogenic_foci", nodule=name)
        )
    lobe = value("lobe")
    if lobe in ("right", "left") and assessment.max_dimension_mm is not None:
        lobe_dims = [v for v in (value_of(fields, f"gland.{lobe}_lobe") or {}).values() if v]
        if lobe_dims and assessment.max_dimension_mm > max(lobe_dims):
            issues.append(
                _issue(
                    "NODULE_LARGER_THAN_LOBE",
                    Severity.WARNING,
                    p + "size",
                    nodule=name,
                    lobe=LOBE_LABEL.format(side=SIDE_LABELS[str(lobe)]),
                )
            )
    return issues


def _inference_issues(p: str, name: str, fields: Mapping[str, FieldState]) -> list[Issue]:
    """A value still suggested by an ontology inference rule (e.g. N01) needs confirming."""
    issues: list[Issue] = []
    for rule in _ONTOLOGY.inferences:
        for key in rule.set:
            st = fields.get(p + key)
            if (
                st is not None
                and st.status is FieldStatus.SUGGESTED
                and st.evidence is not None
                and st.evidence.rule == rule.id
            ):
                issues.append(_issue(rule.issue, Severity.WARNING, p + key, nodule=name))
    return issues


def _constraint_issues(p: str, name: str, fields: Mapping[str, FieldState]) -> list[Issue]:
    """Ontology constraints (value combinations that contradict ACR TI-RADS)."""
    nodule: dict[str, str | list[str] | None] = {}
    for key in _CONSTRAINT_FIELDS:
        v = value_of(fields, p + key)
        nodule[key] = v if isinstance(v, str | list) else None
    issues: list[Issue] = []
    for violation in _ONTOLOGY.violations(nodule):
        c = violation.constraint
        labels = OPTION_LABELS
        features = ", ".join(labels[f"nodule.{f}"].get(v, v).lower() for f, v in violation.features)
        anchor = c.anchor or violation.features[0][0]
        issues.append(
            _issue(c.id, Severity(c.severity), p + anchor, nodule=name, features=features)
        )
    return issues


def value_of(fields: Mapping[str, FieldState], path: str) -> Any:
    """Effective value of a field, None when absent."""
    st = fields.get(path)
    return st.value if st else None


@dataclass(frozen=True)
class ReportFacts:
    """Report-level facts the checks need."""

    fields: Mapping[str, FieldState]
    nodule_ids: Sequence[int]
    defaults_in_use: Sequence[str]
    default_labels: Mapping[str, str]
    stale_sections: Collection[str]
    section_titles: Mapping[str, str]
    clinical_diagnosis: str
    template_name: str
    template_is_normal: bool
    removed_lobes: Collection[str]


def check_report(facts: ReportFacts) -> list[Issue]:
    """Issues that concern the whole report."""
    issues: list[Issue] = []
    f = facts.fields

    def value(path: str) -> object:
        st = f.get(path)
        return st.value if st else None

    for side in ("right", "left"):
        if side not in facts.removed_lobes and value(f"gland.{side}_lobe") is None:
            issues.append(
                _issue(
                    "GLAND_SIZE_MISSING",
                    Severity.INFO,
                    f"gland.{side}_lobe",
                    lobe=LOBE_LABEL.format(side=SIDE_LABELS[side]),
                )
            )
    for side in ("right", "left"):
        if value(f"lymph.{side}.status") is None and value(f"lymph.{side}.description") is None:
            issues.append(
                _issue(
                    "LYMPH_NOT_MENTIONED",
                    Severity.WARNING,
                    f"lymph.{side}.status",
                    side=SIDE_LABELS[side],
                )
            )
    for prefix in ("gland.", "lymph."):
        issues += disagreement_issues(f, prefix)
    if facts.nodule_ids and value("impression") is None:
        issues.append(_issue("CONCLUSION_NOT_DICTATED", Severity.INFO, "impression"))
    if facts.template_is_normal and facts.nodule_ids:
        issues.append(
            _issue("TEMPLATE_HAS_NODULES", Severity.INFO, None, template=facts.template_name)
        )
    if not facts.clinical_diagnosis.strip():
        issues.append(_issue("DIAGNOSIS_MISSING", Severity.INFO, "section.diagnosis"))
    for key in facts.stale_sections:
        issues.append(
            _issue(
                "SECTION_EDITED_STALE",
                Severity.WARNING,
                f"section.{key}",
                section=facts.section_titles.get(key, key),
            )
        )
    pending = [k for k in _DEFAULT_ORDER if k in facts.defaults_in_use]
    if pending:
        items = ", ".join(facts.default_labels.get(k, k) for k in pending)
        issues.append(_issue("DEFAULTS_UNCONFIRMED", Severity.INFO, "defaults", items=items))
    suggested = [s for s in f.values() if s.status is FieldStatus.SUGGESTED]
    if suggested:
        issues.append(
            _issue(
                "SUGGESTIONS_UNCONFIRMED", Severity.INFO, "suggestions", count=str(len(suggested))
            )
        )
    return issues


def completed_checks(
    nodules: Sequence[tuple[int, str, NoduleAssessment]], facts: ReportFacts
) -> list[Issue]:
    """Completeness items that are already satisfied, for the checklist view."""
    f = facts.fields

    def value(path: str) -> object:
        st = f.get(path)
        return st.value if st else None

    def done(code: str, field: str, **kw: str) -> Issue:
        return Issue(
            code=code,
            severity=Severity.INFO,
            field=field,
            message=MSG[code].format(**kw),
            done=True,
        )

    out: list[Issue] = []
    for nid, name, a in nodules:
        p = f"nodules.{nid}."
        if value(p + "lobe") is not None:
            out.append(done("LOCATION_MISSING", p + "lobe", nodule=name))
        if a.tr_status is TrStatus.NOT_SCORED:
            continue
        if value(p + "segment") is not None:
            out.append(done("SEGMENT_MISSING", p + "segment", nodule=name))
        if "size" not in a.missing_features:
            out.append(done("SIZE_MISSING", p + "size", nodule=name))
        exempt = value(p + "composition") in _EXEMPT
        for cat in ("composition",) if exempt else CATEGORIES:
            if cat not in a.missing_features:
                out.append(
                    done(
                        "MISSING_FEATURE",
                        p + cat,
                        nodule=name,
                        feature=FIELD_LABELS[f"nodule.{cat}"],
                    )
                )
    for side in ("right", "left"):
        if side not in facts.removed_lobes and value(f"gland.{side}_lobe") is not None:
            out.append(
                done(
                    "GLAND_SIZE_MISSING",
                    f"gland.{side}_lobe",
                    lobe=LOBE_LABEL.format(side=SIDE_LABELS[side]),
                )
            )
    for side in ("right", "left"):
        if (
            value(f"lymph.{side}.status") is not None
            or value(f"lymph.{side}.description") is not None
        ):
            out.append(done("LYMPH_NOT_MENTIONED", f"lymph.{side}.status", side=SIDE_LABELS[side]))
    if facts.nodule_ids and value("impression") is not None:
        out.append(done("CONCLUSION_NOT_DICTATED", "impression"))
    if facts.clinical_diagnosis.strip():
        out.append(done("DIAGNOSIS_MISSING", "section.diagnosis"))
    return out
