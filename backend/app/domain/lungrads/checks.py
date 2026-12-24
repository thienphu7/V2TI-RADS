"""Checks of a Lung-RADS report: what the physician is reminded of, and what blocks signing.

Owner decision 4 (2026-12-09): signing is blocked only by an exam category the physician read
that differs from a complete computed category, until it is confirmed (as a heard TI-RADS level
is). Everything else is a reminder: missing table inputs, suggested 0 / 4X / S (decision 5) and
the pack ontology's constraints, whose severity is capped at warning here.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping, Sequence
from typing import Any

from app.domain.common.registry import LESION_PREFIX
from app.domain.lungrads.layout import CATEGORY_PATH, S_PATH
from app.domain.lungrads.models import ExamAssessment, Notice
from app.domain.lungrads.view import LungResult, physician_category
from app.forms.ontology import PackOntology
from app.messages.lungrads import MSG
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldValue

_SEVERITY = {"error": Severity.WARNING, "warning": Severity.WARNING, "info": Severity.INFO}
_NODULE_PATH_PREFIX = "nodules."
_COUNT_PATH = "lungs.nodule_count"


def _issue(code: str, severity: Severity, field: str | None, **kw: str) -> Issue:
    text = MSG[code].format_map(defaultdict(str, kw))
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


def _category_issues(result: LungResult, fields: Mapping[str, FieldState]) -> list[Issue]:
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
            features=", ".join(view.missing),
            **kw,
        )
    ]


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
        parts = path.split(".")
        nodule = labels.get(int(parts[1])) if parts[0] == "nodules" else None
        value = _value_text(onto, path, fields.get(path))
        name = f"{nodule}: {_label(onto, path)}" if nodule else _label(onto, path)
        features.append(f"{name} ({value})" if value else name)
    return [_issue("LUNGRADS_NOT_PRINTED", Severity.WARNING, lost[0], features="; ".join(features))]


def _exam_issues(
    result: LungResult, fields: Mapping[str, FieldState], onto: PackOntology
) -> list[Issue]:
    view = result.exam
    issues: list[Issue] = []
    if not view.applicable:
        return [_issue("LUNGRADS_NOT_APPLICABLE", Severity.WARNING, "exam.known_lung_cancer")]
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
        issues.append(_issue("LUNGRADS_SUGGEST_0", Severity.INFO, "lungs.other_findings"))
    if view.suggest_s:
        features = ", ".join(_label(onto, p) for p in view.s_reasons if p in onto.fields)
        issues.append(_issue("LUNGRADS_SUGGEST_S", Severity.INFO, S_PATH, features=features))
    return issues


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
) -> list[Issue]:
    """Every Lung-RADS issue of a report, in display order."""
    labels = dict(nodules)
    return [
        *_category_issues(result, fields),
        *_exam_issues(result, fields, onto),
        *_nodule_issues(assessment, result, fields, labels, onto),
        *constraint_issues(onto, fields, labels),
    ]
