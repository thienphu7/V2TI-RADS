"""The constraints of a pack ontology: values that do not go together, as reminders.

A constraint holds ``if`` (every condition), then ``forbid`` (values that must not be there),
``require`` (fields that must all be filled) or ``require_any``. A condition on a value lists
the values, ``{not: []}`` for any, or for a size ``{min, lt}`` with limits named in the pack's
``thresholds`` (the largest diameter). ``unless`` lifts the constraint when any of its conditions
holds. Severity is at most a warning: none blocks signing.
"""

from collections import defaultdict
from collections.abc import Callable, Mapping
from typing import Any

from app.domain.common.registry import LESION_PREFIX
from app.forms.ontology import PackOntology
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldValue

_SEVERITY = {"error": Severity.WARNING, "warning": Severity.WARNING, "info": Severity.INFO}


def largest_mm(value: FieldValue) -> float | None:
    """The largest diameter of a size."""
    axes = value.values() if isinstance(value, dict) else ()
    return max((float(v) for v in axes if isinstance(v, int | float) and v > 0), default=None)


def _in_range(value: FieldValue, wanted: Mapping[str, str], limits: Mapping[str, float]) -> bool:
    size = largest_mm(value)
    if size is None:
        return False
    return ("min" not in wanted or size >= limits[wanted["min"]]) and (
        "lt" not in wanted or size < limits[wanted["lt"]]
    )


def _matches(value: FieldValue, wanted: Any, limits: Mapping[str, float]) -> list[str]:
    """The values of ``value`` the condition names; ``{not: []}`` names any value at all."""
    if isinstance(wanted, Mapping) and wanted.keys() & {"min", "lt"}:
        return ["size"] if _in_range(value, wanted, limits) else []
    present = value if isinstance(value, list) else [] if value is None else [value]
    if isinstance(wanted, Mapping) and wanted.get("not") == []:
        return [str(v) for v in present]
    if not isinstance(wanted, list):
        return []
    return [str(v) for v in present if v in wanted]


def _constraint_issue(
    rule: Mapping[str, Any],
    value_of: Callable[[str], FieldValue],
    onto: PackOntology,
    name: str,
    field_of: Callable[[str], str],
    limits: Mapping[str, float],
) -> Issue | None:
    for key, wanted in (rule.get("if") or {}).items():
        if not _matches(value_of(key), wanted, limits):
            return None
    for key, wanted in (rule.get("unless") or {}).items():
        if _matches(value_of(key), wanted, limits):
            return None
    features: list[str] = []
    hit: str | None = None
    for key, wanted in (rule.get("forbid") or {}).items():
        for v in _matches(value_of(key), wanted, limits):
            values = onto.values_of(key) if key in onto.fields else {}
            features.append(values[v].label.lower() if v in values else v)
            hit = hit or key
    empty = [k for k in rule.get("require") or [] if value_of(k) in (None, [], "")]
    hit = hit or next(iter(empty), None)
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
    onto: PackOntology,
    fields: Mapping[str, FieldState],
    labels: Mapping[int, str],
    limits: Mapping[str, float] | None = None,
) -> list[Issue]:
    """The pack's constraints, checked once per report or once per lesion.

    ``limits``: the pack's ``thresholds``, for conditions on a size.
    """

    def value(path: str) -> FieldValue:
        st = fields.get(path)
        return st.value if st else None

    issues: list[Issue] = []
    for rule in onto.constraints:
        keys = [
            *(rule.get("if") or {}),
            *(rule.get("forbid") or {}),
            *(rule.get("require") or []),
            *(rule.get("require_any") or []),
        ]
        if not any(k.startswith(LESION_PREFIX) for k in keys):
            hit = _constraint_issue(rule, value, onto, "", lambda k: k, limits or {})
            issues.extend([hit] if hit else [])
            continue
        for nid, name in labels.items():

            def nodule_path(key: str, nid: int = nid) -> str:
                if key.startswith(LESION_PREFIX):
                    return f"nodules.{nid}.{key.removeprefix(LESION_PREFIX)}"
                return key

            def value_of(key: str, path: Callable[[str], str] = nodule_path) -> FieldValue:
                return value(path(key))

            hit = _constraint_issue(rule, value_of, onto, name, nodule_path, limits or {})
            issues.extend([hit] if hit else [])
    return issues
