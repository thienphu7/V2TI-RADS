"""In-app edit rate: how much of the draft physicians change (board KPI, ADR 0011).

For each finalized case:

- edits = report fields whose physician value differs from the suggestion shown when it was set
  (a value filled in where the draft was empty, or cleared, counts too), plus one per nodule the
  physician added or removed by hand;
- slots = the fields of the signed report.

Confirming a suggestion (one, all at once, or by signing) is not an edit. Cases are grouped by
the ASR engine that wrote most transcript lines ("typed" when none) and by the SLM model whose
answer the case used ("none" without one). Only counts leave this module: no case or patient
identifiers.
"""

import statistics
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from app.schemas.reports import ReportStatus, StoredReport
from app.services.reports import ReportService

_HAND_FLAGS = ("._added", "._removed")


@dataclass(frozen=True)
class CaseEdits:
    """Edits and slots of one finalized case, with the pipeline that drafted it."""

    asr: str
    slm: str
    edits: int
    slots: int


def case_edits(service: ReportService, report: StoredReport) -> CaseEdits:
    """The edits a physician made to one finalized case's draft."""
    fields = service.get(report.id).fields
    edits = 0
    for path, ov in report.state.overrides.items():
        if path.endswith(_HAND_FLAGS):
            edits += ov.value is True
        elif path in fields and ov.value != ov.suggestion:
            edits += 1
    engines = Counter(s.engine or "typed" for s in report.state.transcript)
    asr = engines.most_common(1)[0][0] if engines else "typed"
    record = report.state.slm
    answer = service.systems.of_report(report.form_id).answer
    slm = record.model if record is not None and answer.read(record) is not None else "none"
    return CaseEdits(asr=asr, slm=slm, edits=edits, slots=len(fields))


def edit_rates(service: ReportService, reports: Iterable[StoredReport]) -> list[dict[str, object]]:
    """One row per (ASR, SLM) pipeline, then one for all finalized cases.

    ``edit_rate`` is the mean of the per-case rates (the benchmark's definition); ``pooled`` is
    all edits over all slots.
    """
    cases = [
        case_edits(service, r)
        for r in reports
        if r.status is ReportStatus.FINALIZED and r.state.transcript
    ]
    groups: dict[tuple[str, str], list[CaseEdits]] = {}
    for c in cases:
        groups.setdefault((c.asr, c.slm), []).append(c)
    rows = [_row(asr, slm, cs) for (asr, slm), cs in sorted(groups.items())]
    if cases:
        rows.append(_row("all", "all", cases))
    return rows


def _row(asr: str, slm: str, cases: list[CaseEdits]) -> dict[str, object]:
    slots = sum(c.slots for c in cases)
    return {
        "asr": asr,
        "slm": slm,
        "cases": len(cases),
        "edit_rate": round(statistics.fmean(c.edits / max(c.slots, 1) for c in cases), 4),
        "pooled": round(sum(c.edits for c in cases) / max(slots, 1), 4),
        "edits": sum(c.edits for c in cases),
        "slots": slots,
    }
