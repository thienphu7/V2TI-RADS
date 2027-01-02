"""Checks of a Lung-RADS report: what the physician is reminded of, and what blocks signing.

Owner decision 4 (2026-12-09): signing is blocked only by an exam category the physician read
that differs from a complete computed category, until it is confirmed (as a heard TI-RADS level
is). Everything else is a reminder: missing table inputs, suggested 0 / 4X / S (decision 5) and
the pack ontology's constraints, whose severity is capped at warning here.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from datetime import date
from typing import Any

from app.domain.common.registry import LESION_PREFIX
from app.domain.common.text import format_number
from app.domain.lungrads.dates import parse_date
from app.domain.lungrads.layout import CATEGORY_PATH, S_PATH
from app.domain.lungrads.models import (
    ExamAssessment,
    GrowthCheck,
    GrowthUnit,
    NoduleAssessment,
    Notice,
    RuleId,
    ZeroReason,
)
from app.domain.lungrads.negation import lung_denials
from app.domain.lungrads.view import LungResult, physician_category
from app.forms.ontology import PackOntology
from app.messages.lungrads import GROWN_PART, MSG
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldValue, Suggestion

_SEVERITY = {"error": Severity.WARNING, "warning": Severity.WARNING, "info": Severity.INFO}
_NODULE_PATH_PREFIX = "nodules."
_COUNT_PATH = "lungs.nodule_count"
_DATE_PATH = "exam.comparison_date"
_UNITS = {GrowthUnit.MM: "mm", GrowthUnit.MM3: "mm³"}
# notices about the exam that are said as they are, with the field they are about
_EXAM_NOTICES = (
    (Notice.ZERO_NOT_REPEATED, "exam.prior_category_0"),
    (Notice.CHRONIC_NODULAR_DISEASE, "lungs.chronic_nodular_disease"),
    (Notice.CYST_COMPONENT_SEPARATE, "cyst.component"),
)
_STEP_NOTICES = (Notice.STEP_INTERVAL_UNKNOWN, Notice.STEP_OTHER_INTERVAL)
_DENIED = "LUNGRADS_NEGATED_QUOTE"


def _issue(code: str, severity: Severity, field: str | None, variant: str = "", **kw: str) -> Issue:
    """A reminder; ``variant`` picks another wording of the same code."""
    text = MSG[code + variant].format_map(defaultdict(str, kw))
    return Issue(code=code, severity=severity, field=field, message=text)


def field_key(path: str) -> str:
    """Ontology key of a concrete path (``nodules.3.size`` -> ``nodule.size``)."""
    parts = path.split(".")
    if parts[0] == "nodules" and len(parts) == 3:
        return LESION_PREFIX + parts[2]
    return path


def _label(onto: PackOntology, path: str) -> str:
    key = field_key(path)
    label = onto.fields[key].label if key in onto.fields else key
    return label[:1].lower() + label[1:]


def _named(onto: PackOntology, path: str, labels: Mapping[int, str]) -> str:
    """A field in words, with its nodule: "Nốt 2: tỷ trọng"."""
    parts = path.split(".")
    nodule = labels.get(int(parts[1])) if parts[0] == "nodules" else None
    return f"{nodule}: {_label(onto, path)}" if nodule else _label(onto, path)


def _category_issues(
    result: LungResult,
    fields: Mapping[str, FieldState],
    labels: Mapping[int, str],
    onto: PackOntology,
) -> list[Issue]:
    view = result.exam
    stated, confirmed = physician_category(fields)
    computed = view.computed_category
    if not view.applicable or stated is None or computed is None or stated.value == computed:
        return []
    if stated.value == "4X" and computed in ("3", "4A", "4B"):
        return []  # the physician's 4X upgrade (X-4X), not a mismatch
    kw = {"stated": stated.value, "computed": computed}
    if confirmed:
        return [_issue("LUNGRADS_PHYSICIAN_CATEGORY", Severity.WARNING, CATEGORY_PATH, **kw)]
    if view.complete:
        return [_issue("LUNGRADS_MISMATCH", Severity.ERROR, CATEGORY_PATH, **kw)]
    return [
        _issue(
            "LUNGRADS_MISMATCH_PROVISIONAL",
            Severity.WARNING,
            CATEGORY_PATH,
            features=", ".join(_named(onto, p, labels) for p in view.missing),
            **kw,
        )
    ]


def _growth_issues(
    a: NoduleAssessment, name: str, fields: Mapping[str, FieldState], onto: PackOntology
) -> list[Issue]:
    """Measured growth, of the nodule and of its solid component, against what was said."""
    checks: tuple[tuple[str, str, GrowthCheck | None, Notice | None], ...] = (
        ("nodule", "evolution", a.growth, a.growth_notice),
        ("solid_component", "solid_component_evolution", a.solid_growth, a.solid_growth_notice),
    )
    issues = []
    for part, key, growth, notice in checks:
        if growth is None or notice is None:
            continue
        path = f"nodules.{a.nodule_id}.{key}"
        said = _value_text(onto, path, fields.get(path)) or _value_text(
            onto, path, fields.get(f"nodules.{a.nodule_id}.evolution")
        )
        issues.append(
            _issue(
                f"LUNGRADS_{notice.value}",
                Severity.WARNING,
                path,
                nodule=name,
                part=GROWN_PART[part],
                delta=format_number(growth.delta),
                unit=_UNITS[growth.unit],
                prior=format_number(growth.prior),
                current=format_number(growth.current),
                days=str(growth.interval_days),
                said=said,
            )
        )
    return issues


def _nodule_issues(
    assessment: ExamAssessment,
    result: LungResult,
    fields: Mapping[str, FieldState],
    labels: Mapping[int, str],
    onto: PackOntology,
) -> list[Issue]:
    issues: list[Issue] = []
    for a in assessment.nodules:
        if a.nodule_id is None or not a.nodule_id.isdigit():
            continue
        nid = int(a.nodule_id)
        view = result.nodules.get(nid)
        if view is None:
            continue
        name = labels.get(nid, a.nodule_id)
        if view.missing:
            features = ", ".join(_label(onto, p) for p in view.missing)
            issues.append(
                _issue(
                    "LUNGRADS_INCOMPLETE",
                    Severity.WARNING,
                    view.missing[0],
                    where=f"{name}: ",
                    features=features,
                )
            )
        issues += _growth_issues(a, name, fields, onto)
        if Notice.JUXTAPLEURAL_UNCONFIRMED in a.notices:
            path = f"nodules.{nid}.pleural_contact"
            code = "LUNGRADS_JUXTAPLEURAL_UNCONFIRMED"
            issues.append(_issue(code, Severity.INFO, path, nodule=name))
        prior_path = f"nodules.{nid}.prior_category"
        for notice in _STEP_NOTICES:
            if notice in a.notices:
                prior = fields.get(prior_path)
                issues.append(
                    _issue(
                        f"LUNGRADS_{notice.value}",
                        Severity.WARNING,
                        prior_path,
                        variant="_4B" if prior and prior.value == "4B" else "",
                        nodule=name,
                        prior=str(prior.value) if prior else "",
                    )
                )
        stated = fields.get(f"nodules.{nid}.physician_category")
        if a.category_mismatch and a.category is not None and stated is not None:
            issues.append(
                _issue(
                    "LUNGRADS_NODULE_MISMATCH",
                    Severity.WARNING,
                    stated.path,
                    nodule=name,
                    stated=str(stated.value),
                    computed=a.category.value,
                )
            )
        if a.suggest_4x and a.category is not None:
            issues.append(
                _issue(
                    "LUNGRADS_SUGGEST_4X",
                    Severity.INFO,
                    f"nodules.{nid}.physician_category",
                    nodule=name,
                    category=a.category.value,
                )
            )
    return issues


def _value_text(onto: PackOntology, path: str, st: FieldState | None) -> str:
    """A choice or multi value by its pack labels, for a reminder; empty for other values."""
    key = field_key(path)
    if st is None or key not in onto.fields:
        return ""
    values = onto.values_of(key)
    items = st.value if isinstance(st.value, list) else [st.value]
    return ", ".join(values[v].label.lower() for v in items if isinstance(v, str) and v in values)


def not_printed_issue(
    paths: Sequence[str],
    fields: Mapping[str, FieldState],
    labels: Mapping[int, str],
    onto: PackOntology,
    named: Collection[str | None],
) -> list[Issue]:
    """One reminder for the values no sentence of the report says and no reminder names yet."""
    lost = [p for p in paths if p not in named and field_key(p) in onto.fields]
    if not lost:
        return []
    features = []
    for path in lost:
        value = _value_text(onto, path, fields.get(path))
        name = _named(onto, path, labels)
        features.append(f"{name} ({value})" if value else name)
    return [_issue("LUNGRADS_NOT_PRINTED", Severity.WARNING, lost[0], features="; ".join(features))]


def _date_issues(fields: Mapping[str, FieldState], exam_date: date | None) -> list[Issue]:
    """A prior exam date that cannot be used: unclear, or later than this exam."""
    st = fields.get(_DATE_PATH)
    if st is None or not isinstance(st.value, str) or not st.value.strip():
        return []
    prior = parse_date(st.value)
    if prior is not None and (exam_date is None or prior <= exam_date):
        return []
    return [_issue("LUNGRADS_COMPARISON_DATE", Severity.WARNING, _DATE_PATH, date=st.value.strip())]


def _review_issues(result: LungResult, onto: PackOntology) -> list[Issue]:
    """The category rests on a rule no physician has approved yet."""
    view = result.exam
    rows = {row["id"]: row["label"] for row in onto.assessment.get("awaiting_review") or []}
    # P6 is about S: the S reminder says it
    names = [str(rows.get(r, r)) for r in view.awaiting_review if r != RuleId.P6]
    if not names:
        return []
    return [
        _issue(
            "LUNGRADS_AWAITING_REVIEW",
            Severity.INFO,
            CATEGORY_PATH,
            category=view.category or "",
            features="; ".join(names),
        )
    ]


def _exam_issues(
    result: LungResult,
    fields: Mapping[str, FieldState],
    onto: PackOntology,
    exam_date: date | None,
) -> list[Issue]:
    view = result.exam
    issues: list[Issue] = []
    if not view.applicable:
        rows = onto.assessment.get("not_applicable_when") or [{}]
        note = str(rows[0].get("acr_note", 16))
        path = "exam.known_lung_cancer"
        return [_issue("LUNGRADS_NOT_APPLICABLE", Severity.WARNING, path, note=note)]
    issues += _date_issues(fields, exam_date)
    exam_missing = [p for p in view.missing if not p.startswith(_NODULE_PATH_PREFIX)]
    if exam_missing:
        issues.append(
            _issue(
                "LUNGRADS_INCOMPLETE",
                Severity.WARNING,
                exam_missing[0],
                where="",
                features=", ".join(_label(onto, p) for p in exam_missing),
            )
        )
    for notice in (Notice.NODULES_NOT_DESCRIBED, Notice.NODULE_COUNT_MISMATCH):
        if notice in view.notices:
            code = f"LUNGRADS_{notice.value}"
            count = _value_text(onto, _COUNT_PATH, fields.get(_COUNT_PATH))
            described = str(len(result.nodules))
            issues.append(
                _issue(code, Severity.WARNING, _COUNT_PATH, count=count, described=described)
            )
    if view.suggest_0:
        dense = ZeroReason.CONSOLIDATION in view.zero_reasons
        path = "lungs.consolidation" if dense else "lungs.other_findings"
        variant = "_CONSOLIDATION" if dense else ""
        issues.append(_issue("LUNGRADS_SUGGEST_0", Severity.INFO, path, variant=variant))
    for notice, path in _EXAM_NOTICES:
        if notice in view.notices:
            issues.append(_issue(f"LUNGRADS_{notice.value}", Severity.INFO, path))
    if view.suggest_s:
        features = ", ".join(_label(onto, p) for p in view.s_reasons if p in onto.fields)
        issues.append(_issue("LUNGRADS_SUGGEST_S", Severity.INFO, S_PATH, features=features))
    return [*issues, *_review_issues(result, onto)]


# -- ontology constraints ------------------------------------------------------------------------


def _matches(value: FieldValue, wanted: Any) -> list[str]:
    """The values of ``value`` the condition names; ``{not: []}`` names any value at all."""
    present = value if isinstance(value, list) else [] if value is None else [value]
    if isinstance(wanted, Mapping) and wanted.get("not") == []:
        return [str(v) for v in present]
    if not isinstance(wanted, list):
        return []
    return [str(v) for v in present if v in wanted]


def _constraint_issue(
    rule: Mapping[str, Any],
    value_of: Any,
    onto: PackOntology,
    name: str,
    field_of: Any,
) -> Issue | None:
    for key, wanted in (rule.get("if") or {}).items():
        if not _matches(value_of(key), wanted):
            return None
    features: list[str] = []
    hit: str | None = None
    for key, wanted in (rule.get("forbid") or {}).items():
        for v in _matches(value_of(key), wanted):
            values = onto.values_of(key) if key in onto.fields else {}
            features.append(values[v].label.lower() if v in values else v)
            hit = hit or key
    required = rule.get("require_any") or []
    if required and all(value_of(k) in (None, [], "") for k in required):
        hit = required[0]
    if hit is None:
        return None
    message = str(rule.get("message", "")).format_map(
        defaultdict(str, {"nodule": name, "features": ", ".join(features)})
    )
    return Issue(
        code=str(rule.get("id")),
        severity=_SEVERITY.get(str(rule.get("severity")), Severity.WARNING),
        field=field_of(hit),
        message=message,
    )


def constraint_issues(
    onto: PackOntology, fields: Mapping[str, FieldState], labels: Mapping[int, str]
) -> list[Issue]:
    """The pack's constraints, checked once per report or once per nodule."""

    def value(path: str) -> FieldValue:
        st = fields.get(path)
        return st.value if st else None

    issues: list[Issue] = []
    for rule in onto.constraints:
        keys = [
            *(rule.get("if") or {}),
            *(rule.get("forbid") or {}),
            *(rule.get("require_any") or []),
        ]
        if not any(k.startswith(LESION_PREFIX) for k in keys):
            hit = _constraint_issue(rule, value, onto, "", lambda k: k)
            issues.extend([hit] if hit else [])
            continue
        for nid, name in labels.items():

            def nodule_path(key: str, nid: int = nid) -> str:
                if key.startswith(LESION_PREFIX):
                    return f"nodules.{nid}.{key.removeprefix(LESION_PREFIX)}"
                return key

            hit = _constraint_issue(
                rule, lambda k, f=nodule_path: value(f(k)), onto, name, nodule_path
            )
            issues.extend([hit] if hit else [])
    return issues


def lung_issues(
    assessment: ExamAssessment,
    result: LungResult,
    fields: Mapping[str, FieldState],
    nodules: Sequence[tuple[int, str]],
    onto: PackOntology,
    exam_date: date | None = None,
    denied: Mapping[str, Suggestion] | None = None,
) -> list[Issue]:
    """Every Lung-RADS issue of a report, in display order.

    ``denied``: the LLM values left out because their quote denies them.
    """
    labels = dict(nodules)
    return [
        *_category_issues(result, fields, labels, onto),
        *_exam_issues(result, fields, onto, exam_date),
        *_nodule_issues(assessment, result, fields, labels, onto),
        *lung_denials(onto).issues(denied or {}, fields, labels, _DENIED, MSG[_DENIED]),
        *constraint_issues(onto, fields, labels),
    ]
