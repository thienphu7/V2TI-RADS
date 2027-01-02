"""The reminders of a form pack's report, and what blocks signing.

Signing is blocked only by a category the physician read that differs from the computed one, or has
none to compare with, until it is confirmed (owner decision 4 of 2026-12-09, for Lung-RADS).
Everything else reminds, also a place said to be normal with a lesion in it: a follicle or a normal
lymph node may lie in a normal organ (owner, 2027-01-02).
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

# "3 phân 2", "3 phân rưỡi": the digit after the unit is a tenth of it
_TENTHS = re.compile(
    r"(\d+)\s*(?:cm|phân|xen(?: ti ?mét)?|centi(?:mét)?)\s+(\d(?![\d.,])|rưỡi)", re.I
)


def centimetres_kept(state: FieldState) -> bool:
    """Whether a size has the very numbers that were said in centimetres (3.2 cm -> 3.2 mm)."""
    if state.status is not FieldStatus.SUGGESTED or state.evidence is None:
        return False
    value = state.value
    sizes = value.values() if isinstance(value, dict) else [value]
    read = {float(v) for v in sizes if isinstance(v, int | float) and not isinstance(v, bool)}
    quote = with_digits(state.evidence.quote, level_shorthand=False, years=True)
    heard = {float(n.replace(",", ".")) for n in _CM.findall(quote)}
    heard |= {float(f"{n}.{5 if part == 'rưỡi' else part}") for n, part in _TENTHS.findall(quote)}
    return bool(read & heard)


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

    def decided(self, path: str) -> bool:
        """Whether the physician confirmed a category: it then waits for no input."""
        st = self.ctx.fields.get(path)
        return st is not None and st.status is FieldStatus.CONFIRMED and bool(st.value)

    def waits_in_a_lesion(self) -> bool:
        """Whether the dictated category of the exam is that of a lesion still to be confirmed.

        Confirming the lesion gives the exam its category, so the exam does not ask as well.
        """
        ctx, said = self.ctx, self.ctx.fields.get(EXAM_CATEGORY)
        if said is None or not said.value or ctx.exam.computed_category is not None:
            return False
        for nid, result in ctx.lesions.items():
            own = ctx.fields.get(f"nodules.{nid}.{LESION_CATEGORY}")
            waits = own is not None and own.status is not FieldStatus.CONFIRMED
            if own and waits and own.value == said.value and result.category is None:
                return True
        return False

    def incomplete(self, missing: Sequence[str], where: str) -> list[Issue]:
        if not missing:
            return []
        features = ", ".join(self.label(p).removeprefix(where) for p in missing)
        words = {"where": where, "features": features}
        return [self.issue("CATEGORY_INCOMPLETE", Severity.WARNING, missing[0], **words)]

    def categories(self, notices: Mapping[str, str]) -> list[Issue]:
        """Of the exam, then of each lesion."""
        ctx, exam = self.ctx, self.ctx.exam
        # notices of a lesion that say its data contradict each other, by the pack
        warnings = ctx.onto.assessment.get("warnings") or ()
        issues = [
            Issue(code=code, severity=Severity.WARNING, field=None, message=notices[code])
            for code in exam.notices
        ]
        if exam.applicable:
            if ctx.layout.conclusion.exam and not self.waits_in_a_lesion():
                issues += self.mismatch(EXAM_CATEGORY, exam.computed_category, "")
            if not self.decided(EXAM_CATEGORY):
                issues += self.incomplete([p for p in exam.missing if field_key(p) == p], "")
        for nid in ctx.nodule_ids:
            result, where = ctx.lesions.get(nid), f"{self.names[nid]}: "
            if result is None or not exam.applicable:
                continue
            category = f"nodules.{nid}.{LESION_CATEGORY}"
            issues += self.mismatch(category, result.category, where)
            if not self.decided(category):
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
            self.issue("NORMAL_WITH_LESION", Severity.WARNING, path, section=title, lesions=names)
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
