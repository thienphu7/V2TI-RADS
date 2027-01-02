"""Score what the app reads for any form made from a pack (``PackSystem``).

Same outcomes as Lung-RADS (``eval/lungrads/lung_score.py``): right, wrong, missed, invented,
misplaced, flipped, lost. What is normal and which axes a size has come from the pack, so a new
form needs cases and no code. Nothing here calls a model.
"""

import json
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "eval" / "lungrads")]

from lung_score import Judge, Score, Values, flat, read_date, score  # noqa: E402

from app.adapters.storage import migrations  # noqa: E402
from app.adapters.storage.sql import SqlStore  # noqa: E402
from app.domain.common.fields import is_valid_value  # noqa: E402
from app.forms import load_form_packs  # noqa: E402
from app.forms.fields import FieldKind  # noqa: E402
from app.forms.ontology import PackOntology  # noqa: E402
from app.schemas.form_answer import FormAnswer  # noqa: E402
from app.schemas.reports import Order, ReportCreate, SegmentSource, SlmRecord  # noqa: E402
from app.schemas.templates import TemplateKind  # noqa: E402
from app.services.rads.pack_system import RESULT, PackSystem  # noqa: E402
from app.services.rads.registry import RadsContext, RadsRegistry  # noqa: E402
from app.services.reports import (  # noqa: E402
    ReportService,
    load_builtin_templates,
    load_rules,
)
from app.services.seed import PATIENTS  # noqa: E402
from app.services.slm import transcript_hash  # noqa: E402

FORMS = ROOT / "data" / "forms"
TIRADS = "tirads-acr-2017"
# always fair to fill in or to leave out: the order gives it, or it is in the reader's own words
FREE = ("exam.clinical_diagnosis", "impression.other")


def judge_of(onto: PackOntology) -> Judge:
    """How the values of a form are compared, from its pack."""

    def same(key: str, gold: Any, read: Any) -> bool:
        if isinstance(gold, bool) or isinstance(read, bool):
            return gold is read
        if isinstance(gold, dict):
            return isinstance(read, dict) and all(
                abs((gold.get(a) or 0) - (read.get(a) or 0)) < 0.05 for a in {*gold, *read}
            )
        if isinstance(gold, list):
            return isinstance(read, list) and set(gold) == set(read)
        if isinstance(gold, int | float):
            return isinstance(read, int | float) and abs(gold - read) < 0.05
        if onto.fields[key].kind is FieldKind.TEXT and isinstance(read, str):
            day = read_date(gold)
            return read_date(read) == day if day else gold.lower() in read.lower()
        return bool(gold == read)

    def abnormal(key: str, value: Any) -> bool | None:
        options = onto.values_of(key)
        benign = {v for v, option in options.items() if option.benign}
        if onto.fields[key].kind is FieldKind.FLAG:
            return value is True
        if not benign:
            return None
        said = value if isinstance(value, list) else [value]
        return any(v not in benign for v in said)

    return Judge(same, abnormal)


@dataclass(frozen=True)
class Reading:
    """What the draft holds after one answer."""

    fields: Values
    nodules: list[Values]
    category: str | None  # of the exam, computed by code
    lesions: tuple[str | None, ...]
    blocked: bool  # a reminder that stops signing


class AppReading:
    """The case service on an in-memory database: no model, no network."""

    def __init__(self, form_id: str, forms_dir: Path = FORMS) -> None:
        rules = load_rules(False)
        system = RadsRegistry(RadsContext(forms_dir, rules), [form_id]).get(form_id)
        if not isinstance(system, PackSystem):
            raise ValueError(f"{form_id} has no system made from its pack")
        self.system = system
        self._store = SqlStore.from_url("sqlite://")
        migrations.upgrade(self._store.engine)
        self._store.save_patient(PATIENTS[0])
        self._service = ReportService(
            self._store,
            rules,
            load_builtin_templates(str(FORMS / TIRADS / "templates")),
            forms=load_form_packs(str(forms_dir), [TIRADS, form_id]),
            allow_draft_forms=True,
        )
        templates = system.templates.values()
        self._template = next(t.id for t in templates if t.kind is TemplateKind.NORMAL)

    def read(self, case: Values, raw: str | None) -> Reading:
        """The draft of the case with this answer; None = the LLM gave none."""
        at = datetime.fromisoformat(case["exam_date"]).replace(tzinfo=UTC)
        body = ReportCreate(
            patient_id=PATIENTS[0].id,
            template_id=self._template,
            form_id=self.system.form_id,
            order=Order(ordered_at=at),
        )
        rid = self._service.create(body).id
        lines = case["input"].splitlines()
        for line in lines:
            self._service.add_segment(rid, line, SegmentSource.TYPED)
        digest = transcript_hash(lines)
        assert digest is not None
        answer = FormAnswer.model_validate_json(raw) if raw else None
        record = SlmRecord(
            transcript_hash=digest,
            model="eval",
            request_version="eval",
            error_code=None if answer else "SLM_INVALID_OUTPUT",
            finished_at=at,
            duration_s=0.0,
        )
        self._service.store_slm_result(rid, self.system.answer.store(record, answer))
        view = self._service.get(rid)
        fields: Values = {}
        nodules: dict[int, Values] = {n.id: {} for n in view.nodules}
        for path, state in view.fields.items():
            if state.value is None:
                continue
            parts = path.split(".")
            if parts[0] == "nodules":
                nodules[int(parts[1])][parts[2]] = state.value
            else:
                fields[path] = state.value
        exam = getattr(view, RESULT)
        lesions = tuple(n.result.category if n.result else None for n in view.nodules)
        blocked = any(i.severity.value == "error" for i in view.issues)
        return Reading(fields, [*nodules.values()], exam.computed_category, lesions, blocked)

    def score(self, case: Values, reading: Reading) -> Score:
        """The reading against what was dictated."""
        known = {**case, "free": [*case.get("free", ()), *FREE], "denied": case.get("denied", [])}
        return score(known, reading.fields, reading.nodules, judge_of(self.system.ontology))

    def close(self) -> None:
        self._store.close()


def answer_of(case: Values, version: str) -> str:
    """The answer of a reader that makes no mistake."""

    def entries(values: Values) -> Values:
        return {k: {"value": v, "quote": None} for k, v in values.items()}

    gold = case["gold"]
    nodules = [{"quote": None, "fields": entries(x)} for x in gold["nodules"]]
    return json.dumps(
        {"schema_version": version, "fields": entries(gold["fields"]), "nodules": nodules}
    )


def faults(case: Values, system: PackSystem) -> list[str]:
    """What is wrong with a case itself: a value the form does not accept, no reasoning."""
    out = [] if case["expect"].get("why") else ["no reasoning for the expected category"]
    for path, value in flat(case["gold"]).items():
        if not is_valid_value(path, value, system.registry) or value is None:
            out.append(f"{path} does not accept {value!r}")
    return out


def compared(system: PackSystem, want: str | None, got: str | None) -> str:
    """right, none (not computed), under or over (a lower or higher category than expected)."""
    if want == got:
        return "right"
    if got is None:
        return "none"
    if want is None:
        return "over"
    return "under" if system.rank(got) < system.rank(want) else "over"


def load_cases(path: Path, split: str | None = None) -> list[Values]:
    """The cases of a file, of one split or all."""
    rows = [json.loads(x) for x in path.read_text("utf-8").splitlines() if x.strip()]
    return [r for r in rows if split is None or r.get("split") == split]


def totals(scores: Sequence[Score]) -> dict[str, int]:
    """Values by outcome over every case."""
    names = ("right", "wrong", "missed", "invented", "misplaced", "flipped", "lost")
    counts = {name: sum(len(getattr(s, name)) for s in scores) for name in names}
    counts["lesions_missed"] = sum(s.nodules_missed for s in scores)
    counts["lesions_invented"] = sum(s.nodules_invented for s in scores)
    return counts
