"""Score what the app reads from a lung dictation against the values it was written from.

An answer goes through the app's own code (``AppReading``): keys and values the form refuses are
dropped, then the engine computes the category and the checks write their reminders. Each value is
then right, wrong, missed (said, not read) or invented (read, not said). On top of that:

- misplaced: a wrong or invented value of a nodule that belongs to another nodule of the case;
- flipped: a negation turned around, i.e. normal read as abnormal or the reverse, or a finding the
  dictation denies;
- lost: an abnormal finding missing from the reading or read as normal.

Fields in the case's ``free`` list follow from other values or hold free text; they do not count.
"""

import itertools
import json
import math
import random
import re
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "backend") not in sys.path:
    sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.storage import migrations  # noqa: E402
from app.adapters.storage.sql import SqlStore  # noqa: E402
from app.domain.common.llm_answer import AnswerSegment, read_answer  # noqa: E402
from app.domain.lungrads.negation import lung_denials  # noqa: E402
from app.domain.lungrads.template import LungTemplateKind  # noqa: E402
from app.forms import load_form_packs  # noqa: E402
from app.schemas.lungrads import LungExtraction  # noqa: E402
from app.schemas.reports import Order, ReportCreate, SegmentSource, SlmRecord  # noqa: E402
from app.services.rads.lungrads import LungRadsSystem  # noqa: E402
from app.services.reports import (  # noqa: E402
    ReportService,
    load_builtin_templates,
    load_rules,
)
from app.services.seed import PATIENTS  # noqa: E402
from app.services.slm import transcript_hash  # noqa: E402

FORM_ID = "lungrads-2022"
FORMS = ROOT / "data" / "forms"
Values = dict[str, Any]
RANK = {c: i for i, c in enumerate(("0", "1", "2", "3", "4A", "4B", "4X"))}

# the value of each field that says "nothing abnormal"
NORMAL: dict[str, Any] = {
    "airway.nodule": "none",
    "pleura.status": "normal",
    "lymph.mediastinal_hilar": "absent",
    "heart.status": "normal",
    "aorta.status": "normal",
    "coronary.calcification": "none",
    "esophagus.status": "normal",
    "bones.status": "normal",
    "soft_tissue.status": "normal",
    "breast.status": "normal",
    "neck_base.status": "normal",
    "adrenal.status": "normal",
    "lungs.nodule_count": "none",
    "lungs.fully_evaluable": "yes",
    "aorta.wall_calcification": False,
    "exam.known_lung_cancer": False,
    "incidental.significant": False,
    "nodule.calcification": "none",
    "nodule.fat": "absent",
    "nodule.juxtapleural": "none",
    "nodule.cavitary": False,
}
# lists of findings: any entry is abnormal
FINDINGS = {"pleura.findings", "lungs.other_findings", "nodule.suspicious_features"}
_DMY = re.compile(r"(\d{1,2})\s*(?:[/.-]|tháng)\s*(\d{1,2})\s*(?:[/.-]|năm)\s*(\d{4})")
_ISO = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})")


def field_key(path: str) -> str:
    """``nodules.0.size`` -> ``nodule.size``."""
    parts = path.split(".")
    return f"nodule.{parts[2]}" if parts[0] == "nodules" else path


def flat(gold: Values) -> Values:
    """Every value of a gold record by path, nodules counted from 0."""
    out = dict(gold["fields"])
    for i, nodule in enumerate(gold["nodules"]):
        out.update({f"nodules.{i}.{k}": v for k, v in nodule.items()})
    return out


def read_date(text: str) -> date | None:
    """A date in any usual spelling; day before month."""
    if m := _ISO.search(text):
        y, mo, d = m.groups()
    elif m := _DMY.search(text):
        d, mo, y = m.groups()
    else:
        return None
    try:
        return date(int(y), int(mo), int(d))
    except ValueError:
        return None


def same(key: str, gold: Any, read: Any) -> bool:
    """Whether a value read is the one dictated."""
    if key == "exam.comparison_date":
        return isinstance(read, str) and read_date(read) == date.fromisoformat(gold)
    if isinstance(gold, dict):
        return isinstance(read, dict) and all(
            abs((gold.get(a) or 0) - (read.get(a) or 0)) < 0.05 for a in ("long_mm", "short_mm")
        )
    if isinstance(gold, list):
        return isinstance(read, list) and set(gold) == set(read)
    if isinstance(gold, bool) or isinstance(read, bool):
        return gold is read
    if isinstance(gold, int | float):
        return isinstance(read, int | float) and abs(gold - read) < 0.05
    if key.endswith(".description"):
        return isinstance(read, str) and gold in read.lower()
    return bool(gold == read)


@dataclass
class Score:
    """Paths by outcome; a nodule's path uses its place in the gold, ``+n`` when it has none."""

    right: list[str] = field(default_factory=list)
    wrong: list[str] = field(default_factory=list)
    missed: list[str] = field(default_factory=list)
    invented: list[str] = field(default_factory=list)
    misplaced: list[str] = field(default_factory=list)
    flipped: list[str] = field(default_factory=list)
    lost: list[str] = field(default_factory=list)
    nodules_missed: int = 0
    nodules_invented: int = 0

    @property
    def edits(self) -> int:
        """Values the physician has to change."""
        return len(self.wrong) + len(self.missed) + len(self.invented)

    @property
    def filled(self) -> int:
        """Values dictated or read: the strict base of the edit rate."""
        return len(self.right) + self.edits


Same = Callable[[str, Any, Any], bool]


@dataclass(frozen=True)
class Judge:
    """How a form's values are compared; Lung-RADS here, the other packs in ``eval/packs``.

    ``abnormal``: True / False for an abnormal / normal value, None when the field has no sides.
    """

    same: Same
    abnormal: Callable[[str, Any], bool | None]


def _agreement(gold: Values, read: Values, same: Same) -> int:
    return sum(
        (3 if k == "size" else 1)
        for k, v in gold.items()
        if k in read and same(f"nodule.{k}", v, read[k])
    )


def match(gold: Sequence[Values], read: Sequence[Values], same: Same = same) -> list[int | None]:
    """For each gold nodule the one read for it: the pairing that agrees most, then the order."""
    slots: list[int | None] = [*range(len(read)), *([None] * len(gold))]
    best: tuple[int, int] = (-1, 0)
    chosen: list[int | None] = []
    for pick in itertools.permutations(slots, len(gold)):
        agree = sum(
            _agreement(g, read[j], same) for g, j in zip(gold, pick, strict=True) if j is not None
        )
        paired = sum(j is not None for j in pick)
        in_order = -sum(abs(i - j) for i, j in enumerate(pick) if j is not None)
        if (agree * 100 + paired, in_order) > best or not chosen:
            best, chosen = (agree * 100 + paired, in_order), list(pick)
    return chosen


def _abnormal(key: str, value: Any) -> bool | None:
    """True / False for an abnormal / normal value; None when the field has no such sides."""
    if key in FINDINGS:
        return bool(value)
    return value != NORMAL[key] if key in NORMAL else None


LUNG = Judge(same, _abnormal)


def score(case: Values, fields: Values, nodules: Sequence[Values], judge: Judge = LUNG) -> Score:
    """Compare one reading with the case's gold."""
    same, abnormal = judge.same, judge.abnormal
    s = Score()
    gold, gold_nodules = flat(case["gold"]), case["gold"]["nodules"]
    pairs = match(gold_nodules, nodules, same)
    read = dict(fields)
    extra = [j for j in range(len(nodules)) if j not in pairs]
    for i, j in [*enumerate(pairs), *((f"+{k}", j) for k, j in enumerate(extra))]:
        if j is not None:
            read.update({f"nodules.{i}.{k}": v for k, v in nodules[j].items()})
    s.nodules_missed, s.nodules_invented = pairs.count(None), len(extra)
    free = set(case["free"])
    for path, want in gold.items():
        key = field_key(path)
        got = read.get(path)
        if got is None and key == "nodule.mean_diameter_mm":
            got = _single_axis(read, path)  # "đường kính 10 mm": the same number, the same mean
        if got is None:
            s.missed.append(path)
        else:
            (s.right if same(key, want, got) else s.wrong).append(path)
        side = abnormal(key, want)
        if side is not None and got is not None and abnormal(key, got) is not side:
            s.flipped.append(path)
        if side and (got is None or not abnormal(key, got)):
            s.lost.append(path)
    for path in read:
        if path in gold or path in free or field_key(path) in free:
            continue
        s.invented.append(path)
    denied = {(d["path"], d["value"]) for d in case["denied"]}
    for path, value in denied:
        got = read.get(path)
        if (value in got if isinstance(got, list) else value == got) and path not in s.flipped:
            s.flipped.append(path)
    s.misplaced = [
        p for p in (*s.wrong, *s.invented) if _of_another(p, read[p], gold_nodules, same)
    ]
    s.flipped.sort()
    return s


def _single_axis(read: Values, path: str) -> float | None:
    size = read.get(path.replace("mean_diameter_mm", "size"))
    if isinstance(size, dict) and size.get("short_mm") is None:
        del read[path.replace("mean_diameter_mm", "size")]
        return size.get("long_mm")
    return None


def _of_another(path: str, value: Any, gold_nodules: Sequence[Values], same: Same) -> bool:
    parts = path.split(".")
    if parts[0] != "nodules" or parts[1].startswith("+"):
        return False
    others = (g for i, g in enumerate(gold_nodules) if i != int(parts[1]))
    return any(parts[2] in g and same(field_key(path), g[parts[2]], value) for g in others)


# -- the app's reading of an answer ----------------------------------------------------------------


@dataclass(frozen=True)
class Reading:
    """What the draft holds after one answer."""

    fields: Values
    nodules: list[Values]
    category: str | None  # computed by the engine
    complete: bool
    reminders: tuple[str, ...]  # codes of the Lung-RADS reminders


def answer_of(case: Values) -> str:
    """The answer of a reader that makes no mistake."""

    def entries(values: Values) -> Values:
        return {k: {"value": v, "quote": None} for k, v in values.items()}

    gold = case["gold"]
    nodules = [{"quote": None, "fields": entries(x)} for x in gold["nodules"]]
    return json.dumps(
        {"schema_version": "0.1", "fields": entries(gold["fields"]), "nodules": nodules}
    )


class AppReading:
    """The case service on an in-memory database: no model, no network."""

    def __init__(self, form_id: str = FORM_ID) -> None:
        self._form_id = form_id
        self._store = SqlStore.from_url("sqlite://")
        migrations.upgrade(self._store.engine)
        self._store.save_patient(PATIENTS[0])
        self._service = ReportService(
            self._store,
            load_rules(False),
            load_builtin_templates(str(FORMS / "tirads-acr-2017" / "templates")),
            forms=load_form_packs(str(FORMS), ["tirads-acr-2017", form_id]),
            allow_draft_forms=True,
        )
        self.system = LungRadsSystem.load(FORMS, form_id)
        self._template = next(
            t.id for t in self.system.templates.values() if t.kind is LungTemplateKind.NORMAL
        )
        self._constraints = {c["id"] for c in self.system.ontology.constraints}

    def read(self, case: Values, raw: str | None) -> Reading:
        """The draft of the case with this answer; None = the LLM gave none."""
        at = datetime.fromisoformat(case["exam_date"]).replace(tzinfo=UTC)
        body = ReportCreate(
            patient_id=PATIENTS[0].id,
            template_id=self._template,
            form_id=self._form_id,
            order=Order(ordered_at=at),
        )
        rid = self._service.create(body).id
        for line in case["input"].splitlines():
            self._service.add_segment(rid, line, SegmentSource.TYPED)
        report = self._store.get_report(rid)
        assert report is not None
        lines = [s.text for s in report.state.transcript]
        digest = transcript_hash(lines)
        assert digest is not None
        answer = LungExtraction.model_validate_json(raw) if raw else None
        record = SlmRecord(
            transcript_hash=digest,
            model="eval",
            request_version="eval",
            lungrads_extraction=answer,
            error_code=None if answer else "SLM_INVALID_OUTPUT",
            finished_at=at,
            duration_s=0.0,
        )
        self._service.store_slm_result(rid, record)
        view = self._service.get(rid)
        assert view.lungrads is not None
        fields: Values = {}
        nodules: list[Values] = []
        if answer is not None:
            result = read_answer(
                answer,
                [AnswerSegment(id=s.id, text=s.text) for s in report.state.transcript],
                self.system.registry,
                self.system.label,
                "eval",
                digest,
            )
            result = lung_denials(self.system.ontology).withhold(result)
            nodules = [{} for _ in result.nodule_ids]
            for path, suggestion in result.suggestions.items():
                parts = path.split(".")
                if parts[0] == "nodules":
                    nodules[result.nodule_ids.index(int(parts[1]))][parts[2]] = suggestion.value
                else:
                    fields[path] = suggestion.value
        codes = [
            i.code
            for i in view.issues
            if i.code.startswith("LUNGRADS_") or i.code in self._constraints
        ]
        exam = view.lungrads
        return Reading(fields, nodules, exam.computed_category, exam.complete, tuple(codes))

    def close(self) -> None:
        self._store.close()


# -- intervals -------------------------------------------------------------------------------------


def wilson(hits: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95 % interval of a proportion of independent cases."""
    if total == 0:
        return 0.0, 1.0
    p, z2 = hits / total, z * z
    mid = (p + z2 / (2 * total)) / (1 + z2 / total)
    half = z / (1 + z2 / total) * math.sqrt(p * (1 - p) / total + z2 / (4 * total * total))
    return (0.0 if hits == 0 else mid - half), (1.0 if hits == total else mid + half)


def boot_ratio(
    pairs: Sequence[tuple[float, float]], draws: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """95 % interval of sum(a) / sum(b), drawing whole cases (values of one case go together)."""
    rnd = random.Random(seed)
    out = []
    for _ in range(draws):
        pick = rnd.choices(pairs, k=len(pairs))
        out.append(sum(a for a, _ in pick) / max(sum(b for _, b in pick), 1e-9))
    out.sort()
    return out[int(0.025 * draws)], out[int(0.975 * draws) - 1]


def percentile(values: Sequence[float], q: float) -> float:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, int(q * len(ordered)))]
