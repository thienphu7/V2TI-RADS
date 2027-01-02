"""The reminders of a form pack's report, and what blocks signing.

Signing is blocked by a category the physician read that differs from the computed one, or has none
to compare with, until it is confirmed (owner decision 4 of 2026-12-09, for Lung-RADS); and by a
place said to be normal with a lesion in it. Everything else reminds.
"""

import re
from collections.abc import Mapping, Sequence

from app.domain.common.constraints import constraint_issues
from app.domain.common.negation import DenialCheck, pack_normal
from app.domain.common.pack_report import (
    EXAM_CATEGORY,
    LESION_CATEGORY,
    PackReportContext,
    normal_with_lesion,
)
from app.domain.common.registry import field_key
from app.domain.common.text import with_digits
from app.messages.pack import PACK_MSG
from app.schemas.assessment import Issue, Severity
from app.schemas.findings import FieldState, FieldStatus, Suggestion

_CM = re.compile(
    r"(\d+(?:[.,]\d+)?)(?=(?:\s*x\s*\d+(?:[.,]\d+)?)*\s*(?:cm\b|phân\b|xen|centi))", re.I
)


def centimetres_kept(state: FieldState) -> bool:
    """Whether a size has the very numbers that were said in centimetres (3.2 cm -> 3.2 mm)."""
    if state.status is not FieldStatus.SUGGESTED or state.evidence is None:
        return False
    value = state.value
    sizes = value.values() if isinstance(value, dict) else [value]
    read = {float(v) for v in sizes if isinstance(v, int | float) and not isinstance(v, bool)}
    quote = with_digits(state.evidence.quote, level_shorthand=False, years=True)
    return bool(read & {float(n.replace(",", ".")) for n in _CM.findall(quote)})


class _Checks:
    def __init__(self, ctx: PackReportContext, names: Mapping[int, str]) -> None:
        self.ctx = ctx
        self.names = names

    def issue(self, code: str, severity: Severity, field: str | None, **words: str) -> Issue:
        text = PACK_MSG[code].format_map({"name": self.ctx.name, "where": "", **words})
        return Issue(code=code, severity=severity, field=field, message=text[:1].upper() + text[1:])

    def label(self, path: str) -> str:
        """A field in words, with its lesion: "Tổn thương 2: kích thước"."""
        key = field_key(path)
        spec = self.ctx.onto.fields.get(key)
        label = spec.label if spec else key
        label = label if label[1:2].isupper() else label[:1].lower() + label[1:]
        nid = int(path.split(".")[1]) if key != path else -1  # -1: a field of the exam
        return f"{self.names[nid]}: {label}" if nid in self.names else label

    def mismatch(self, path: str, computed: str | None, where: str) -> list[Issue]:
        """The physician's category against the computed one, or unconfirmed without one."""
        st = self.ctx.fields.get(path)
        if st is None or not isinstance(st.value, str) or computed == st.value:
            return []
        confirmed = st.status is FieldStatus.CONFIRMED
        if computed is None:
            words = {"stated": st.value, "where": where}
            unsure = self.issue("CATEGORY_NOT_CONFIRMED", Severity.ERROR, path, **words)
            return [] if confirmed else [unsure]
        code = "CATEGORY_BY_PHYSICIAN" if confirmed else "CATEGORY_MISMATCH"
        severity = Severity.WARNING if confirmed else Severity.ERROR
        words = {"stated": st.value, "computed": computed, "where": where}
        return [self.issue(code, severity, path, **words)]

    def incomplete(self, missing: Sequence[str], where: str) -> list[Issue]:
        if not missing:
            return []
        features = ", ".join(self.label(p).removeprefix(where) for p in missing)
        words = {"where": where, "features": features}
        return [self.issue("CATEGORY_INCOMPLETE", Severity.WARNING, missing[0], **words)]

    def categories(self, notices: Mapping[str, str]) -> list[Issue]:
        """Of the exam, then of each lesion."""
        ctx, exam = self.ctx, self.ctx.exam
        # of a lesion: information, unless the pack says that its data contradict each other
        warnings = ctx.onto.assessment.get("warnings") or []
        issues = [
            Issue(code=code, severity=Severity.WARNING, field=None, message=notices[code])
            for code in exam.notices
        ]
        if exam.applicable:
            if ctx.layout.conclusion.exam:
                issues += self.mismatch(EXAM_CATEGORY, exam.computed_category, "")
            issues += self.incomplete([p for p in exam.missing if field_key(p) == p], "")
        for nid in ctx.nodule_ids:
            result, where = ctx.lesions.get(nid), f"{self.names[nid]}: "
            if result is None or not exam.applicable:
                continue
            issues += self.mismatch(f"nodules.{nid}.{LESION_CATEGORY}", result.category, where)
            own = [p for p in result.missing if field_key(p) != p]
            issues += self.incomplete(own, where)
            issues += [
                Issue(
                    code=code,
                    severity=Severity.WARNING if code in warnings else Severity.INFO,
                    field=f"nodules.{nid}",
                    message=where + notices[code],
                )
                for code in result.notices
            ]
        return issues

    def places(self) -> list[Issue]:
        """A breast, ovary or zone said to be normal with a lesion in it."""
        return [
            self.issue("NORMAL_WITH_LESION", Severity.ERROR, path, section=title, lesions=names)
            for path, title, names in normal_with_lesion(self.ctx)
        ]

    def values(self) -> list[Issue]:
        """Sizes that may still be in centimetres."""
        return [
            self.issue("CENTIMETRES_KEPT", Severity.WARNING, path, features=self.label(path))
            for path, st in self.ctx.fields.items()
            if centimetres_kept(st)
        ]

    def review(self) -> list[Issue]:
        """The result rests on a reading no physician has approved yet."""
        rows = self.ctx.onto.assessment.get("awaiting_review") or []
        labels = {row["id"]: row["label"] for row in rows}
        names = [str(labels.get(r, r)) for r in self.ctx.exam.awaiting_review]
        if not names:
            return []
        return [self.issue("AWAITING_REVIEW", Severity.INFO, None, features="; ".join(names))]

    def lost(self, paths: Sequence[str]) -> list[Issue]:
        """One reminder for every value the report does not say."""
        if not paths:
            return []
        features = "; ".join(self.label(p) for p in paths)
        return [self.issue("NOT_PRINTED", Severity.WARNING, paths[0], features=features)]


def pack_issues(
    ctx: PackReportContext,
    names: Mapping[int, str],
    limits: Mapping[str, float],
    notices: Mapping[str, str],
    unprinted: Sequence[str],
    denied: Mapping[str, Suggestion],
) -> list[Issue]:
    """Every reminder of a report, in display order.

    Args:
        ctx: What the report was printed from.
        names: How each lesion is called ("Tổn thương 2").
        limits: The pack's ``thresholds``.
        notices: Texts of the notice codes of the system.
        unprinted: Paths of the values the report does not say.
        denied: The LLM values left out because their quote denies them.
    """
    checks = _Checks(ctx, names)
    check = DenialCheck(ctx.onto, pack_normal(ctx.onto))
    text = PACK_MSG["NEGATED_QUOTE"]
    found = [
        *checks.categories(notices),
        *checks.places(),
        *check.issues(denied, ctx.fields, names, "NEGATED_QUOTE", text),
        *constraint_issues(ctx.onto, ctx.fields, names, limits),
        *checks.values(),
        *checks.review(),
    ]
    named = {issue.field for issue in found}
    return [*found, *checks.lost([p for p in unprinted if p not in named])]
