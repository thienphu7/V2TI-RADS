"""Golden snapshot of what the TI-RADS pipeline sends to the SLM and prints, for the eval cases.

Safety net for the "form pack" refactor (TI-RADS knowledge moved under ``data/forms/<form_id>/``,
loaders by form id): for every test-split case of ``eval/slm/data/cases.jsonl`` the SLM request,
the generated schemas, the findings, the nodule assessments, the issues and the rendered /
printed report must stay byte-identical. ``tests/unit/golden/test_tirads_golden.py`` rebuilds
the snapshot and compares it with ``tests/fixtures/golden/tirads_golden.jsonl``.

What is built, with no model (deterministic):

* once (record ``kind: shared``): the app's SLM request as ``app.main.build_slm`` builds it
  (sha256 of the system prompt, JSON schema, few-shot turns and whole payload, the decoding
  options and the request version string) and sha256 of every file generated from the ontology
  (extraction / assessment schemas, rules JSON, Cypher, the evidence variant of the prompt);
* per case (``kind: case``), the sha of the chat messages the app would send for its transcript,
  and two paths through ``ReportService``: create -> ``add_segment`` per transcript line (typed)
  -> ``get`` (the draft) -> ``finalize`` (the signed, printed report, or the blocking codes):
  - ``rules``: the SLM off, the rules alone fill the draft;
  - ``gold_slm``: the case's gold extraction stored as the SLM answer through
    ``ReportService.store_slm_result`` (what the SLM runner calls), labelled model
    ``gold-replay``: the rules + SLM merge (ADR 0011, SLM as sole source) on a known answer.
  Each path keeps the template used, the SLM state, the nodule results as readable lines
  (TR level, points, size, recommendation), the open issue codes, and hashes of the report
  body (one per section once signed), nodules, checklist (with messages), findings fields and
  the extraction contract. One case per case type also keeps its printed text in full.

Volatile values are kept out: the service runs on a fixed clock (so created/updated/finalized
times and segment times are constant and never recorded), report ids are never recorded,
segment ids (``uuid4``) are replaced by their position in the transcript (``seg0``, ...) where
they appear (evidence, nodule anchors), and the SLM record's time and duration are fixed.
The configuration is pinned to the app's defaults, except ``V2R_ONTOLOGY_PATH`` (the ontology
is the subject of the snapshot): keep it unset when generating.

Usage (repository root, project venv):
  .venv/Scripts/python.exe backend/tests/golden/make_tirads_golden.py          # compare
  .venv/Scripts/python.exe backend/tests/golden/make_tirads_golden.py --write  # rewrite fixture
  .venv/Scripts/python.exe backend/tests/golden/make_tirads_golden.py --show SYN-001
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "backend") not in sys.path:  # run as a script, outside pytest
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.adapters.storage import migrations  # noqa: E402
from app.adapters.storage.sql import SqlStore  # noqa: E402
from app.core.errors import FinalizationBlockedError  # noqa: E402
from app.forms.request import ExtractionRequest  # noqa: E402
from app.forms.tirads import get_ontology  # noqa: E402
from app.forms.tirads.artifacts import (  # noqa: E402
    assessment_schema,
    cypher_graph,
    extraction_schema,
    rules_document,
)
from app.forms.tirads.prompt import extraction_request, system_prompt  # noqa: E402
from app.schemas.extraction import TiradsExtraction  # noqa: E402
from app.schemas.reports import (  # noqa: E402
    ReportCreate,
    ReportRead,
    SegmentSource,
    SlmRecord,
)
from app.services.reports import (  # noqa: E402
    ReportService,
    load_builtin_templates,
    load_rules,
)
from app.services.seed import PATIENTS  # noqa: E402
from app.services.slm import slm_input, transcript_hash  # noqa: E402

CASES_PATH = REPO_ROOT / "eval" / "slm" / "data" / "cases.jsonl"
FIXTURE_PATH = REPO_ROOT / "backend" / "tests" / "fixtures" / "golden" / "tirads_golden.jsonl"
TEMPLATES_DIR = REPO_ROOT / "data" / "forms" / "tirads-acr-2017" / "templates"
FORMAT = "tirads-golden/1"
# the app's defaults (core/config.py Settings), pinned so a local .env cannot change the snapshot
PROMPT_VERSION = "v2"
DEPARTMENT_RULES = True
SLM_SOLE_SOURCE = True
# every report gets its own copy of this seed patient (history included, it is printed), so
# each one is a first examination and the normal -> nodule template switch never depends on
# the order of the cases
PATIENT_ID = "p-demo-01"
# the template a physician would pick for the case type; any other type uses "nodule"
TEMPLATE_BY_TYPE = {"bình thường": "normal", "viêm giáp": "normal", "theo dõi": "follow_up"}
DEFAULT_TEMPLATE_ID = "nodule"
FIXED_TIME = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
GOLD_MODEL = "gold-replay"
HASH_LEN = 12  # per-case hashes: enough to detect a change, short enough to keep the file small
PATHS = ("rules", "gold_slm")


def _canon(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _sha(text: str, length: int | None = HASH_LEN) -> str:
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return digest if length is None else digest[:length]


def load_test_cases(path: Path = CASES_PATH) -> list[dict[str, Any]]:
    """Test-split cases, in file order (eval/slm/prompt.py ``expected_cases("clean")``)."""
    rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    return [c for c in rows if c["split"] == "test"]


def example_ids(cases: list[dict[str, Any]]) -> list[str]:
    """First case of each case type: their printed text is kept in full for reading diffs."""
    seen: dict[str, str] = {}
    for c in cases:
        seen.setdefault(c["type"], c["id"])
    return sorted(seen.values())


def transcript_lines(case: dict[str, Any]) -> list[str]:
    """One typed segment per non-empty line of the case input."""
    return [line for line in case["input"].splitlines() if line.strip()]


# -- shared: the SLM request and the generated files ----------------------------------------


def app_request() -> ExtractionRequest:
    """The SLM request as ``app.main.build_slm`` builds it."""
    return extraction_request(get_ontology(), PROMPT_VERSION)


def _pretty(value: Any) -> str:
    # the formatting of the generated JSON files (app/forms/tirads/export.py)
    return json.dumps(value, ensure_ascii=False, indent=2) + "\n"


def shared_snapshot(cases: list[dict[str, Any]]) -> dict[str, Any]:
    """Everything that does not depend on a case."""
    onto = get_ontology()
    request = app_request()
    rules = load_rules(DEPARTMENT_RULES)
    generated: dict[str, Callable[[], str]] = {
        "extraction_schema": lambda: _pretty(extraction_schema(onto)),
        "assessment_schema": lambda: _pretty(assessment_schema(onto)),
        "rules_document": lambda: _pretty(rules_document(onto)),
        "cypher_graph": lambda: cypher_graph(onto),
        "system_prompt_evidence": lambda: system_prompt(onto, PROMPT_VERSION, evidence=True),
    }
    payload = {
        "system": request.system,
        "schema": request.schema,
        "few_shot": list(request.few_shot),
        "options": request.options,
    }
    return {
        "kind": "shared",
        "format": FORMAT,
        "config": {
            "prompt_version": PROMPT_VERSION,
            "department_rules": DEPARTMENT_RULES,
            "slm_sole_source": SLM_SOLE_SOURCE,
            "templates": {**TEMPLATE_BY_TYPE, "*": DEFAULT_TEMPLATE_ID},
            "patient": PATIENT_ID,
        },
        "versions": {
            "ontology": onto.ontology_version,
            "extraction_schema": onto.extraction_schema_version,
            "rules": rules.rules_version,
        },
        "request": {
            "version": request.version,
            "payload_sha256": _sha(_canon(payload), None),
            "system_sha256": _sha(request.system, None),
            "schema_sha256": _sha(_canon(request.schema), None),
            "few_shot_sha256": _sha(_canon(list(request.few_shot)), None),
            "few_shot_turns": len(request.few_shot),
            "options": request.options,
        },
        "generated_sha256": {name: _sha(build(), None) for name, build in generated.items()},
        "cases": {
            "source": "eval/slm/data/cases.jsonl split=test",
            "count": len(cases),
            "ids_sha256": _sha(_canon([c["id"] for c in cases]), None),
        },
    }


# -- per case: the report service, rules alone and rules + the gold answer as the SLM ---------


def new_service() -> tuple[ReportService, SqlStore]:
    """A service on a fresh in-memory database (as tests/conftest.py builds it), fixed clock."""
    store = SqlStore.from_url("sqlite://")
    migrations.upgrade(store.engine)
    for patient in PATIENTS:
        store.save_patient(patient)
    service = ReportService(
        store,
        load_rules(DEPARTMENT_RULES),
        load_builtin_templates(str(TEMPLATES_DIR)),
        clock=lambda: FIXED_TIME,
        slm_sole_source=SLM_SOLE_SOURCE,
    )
    return service, store


def _new_patient(store: SqlStore, name: str) -> str:
    seed = next(p for p in PATIENTS if p.id == PATIENT_ID)
    pid = 900_000_000 + len(store.list_patients())
    store.save_patient(seed.model_copy(update={"id": f"golden-{name}", "pid": pid}))
    return f"golden-{name}"


@contextmanager
def _views_discarded(service: ReportService) -> Iterator[None]:
    """Skip the case view every call returns while it is thrown away (most of the run time).

    Each ``add_segment`` stores the segment, then rebuilds the whole view for the API answer;
    only the view after the last line is recorded, and it is rebuilt by ``get``.
    """
    service.view = lambda report: None  # type: ignore[method-assign,assignment,return-value]
    try:
        yield
    finally:
        del service.view


def _dictate(
    service: ReportService, store: SqlStore, case: dict[str, Any], path: str, lines: list[str]
) -> str:
    template = TEMPLATE_BY_TYPE.get(case["type"], DEFAULT_TEMPLATE_ID)
    patient = _new_patient(store, f"{case['id']}-{path}")
    rid = service.create(ReportCreate(patient_id=patient, template_id=template)).id
    with _views_discarded(service):
        for line in lines:
            service.add_segment(rid, line, SegmentSource.TYPED)
    return rid


class _Scrub:
    """Replaces the random segment ids of one report by their transcript position."""

    def __init__(self, view: ReportRead) -> None:
        self._ids = {s.id: f"seg{i}" for i, s in enumerate(view.transcript)}

    def __call__(self, value: Any) -> str:
        text = _canon(value)
        for seg_id, name in self._ids.items():
            text = text.replace(seg_id, name)
        return text


def _nodule_line(nodule: dict[str, Any]) -> str:
    a = nodule["assessment"]
    p = a["points"]
    rec = a["recommendation"]
    pts = ",".join(
        "-" if p[k] is None else str(p[k])
        for k in ("composition", "echogenicity", "shape", "margin", "echogenic_foci")
    )
    parts = [
        f"#{nodule['id']}{' non-mass' if nodule['non_mass'] else ''}",
        f"{a['tr_level'] or '-'} {a['tr_status']}",
        f"pts={pts}={'-' if p['total'] is None else p['total']}",
        f"max={a['max_dimension_mm']}",
        f"rec={rec['action']}"
        + (f"@{rec['threshold_mm']}" if rec["threshold_mm"] is not None else "")
        + (f"/{rec['schedule']}" if rec["schedule"] else ""),
    ]
    if a["level_source"] != "points":
        parts.append(f"src={a['level_source']}(computed {a['computed_level']})")
    if a["missing_features"]:
        parts.append("missing=" + ",".join(a["missing_features"]))
    if a["defaulted_features"]:
        parts.append("defaulted=" + ",".join(a["defaulted_features"]))
    return " ".join(parts)


def _sections(view: ReportRead) -> dict[str, str]:
    out = {
        f"section:{s.key}": _sha(_canon(s.model_dump(mode="json"))) for s in view.report.sections
    }
    out["defaults_in_use"] = _sha(_canon(view.report.defaults_in_use))
    return out


def printed_text(view: ReportRead) -> list[str]:
    """The report as printed: section titles and lines, indented."""
    out: list[str] = []
    for section in view.report.sections:
        out.append(f"## {section.title}")
        out.extend("  " * line.indent + line.text for line in section.lines)
    return out


def _view_shas(view: ReportRead) -> dict[str, Any]:
    scrub = _Scrub(view)
    nodules = [n.model_dump(mode="json") for n in view.nodules]
    return {
        "nodules": _sha(scrub(nodules)),
        "checklist": _sha(_canon([i.model_dump(mode="json") for i in view.checklist])),
        "fields": _sha(scrub({k: f.model_dump(mode="json") for k, f in view.fields.items()})),
        "extraction": _sha(_canon(view.extraction.model_dump(mode="json"))),
    }


def _readable(view: ReportRead) -> dict[str, Any]:
    return {
        "nodules": [_nodule_line(n.model_dump(mode="json")) for n in view.nodules],
        # open issues as "<E|W|I>:CODE@field"; messages and the checklist's satisfied items
        # are covered by the checklist hash
        "issues": [f"{i.severity.value[0].upper()}:{i.code}@{i.field}" for i in view.issues],
    }


def _path_snapshot(
    service: ReportService, rid: str, slm: SlmRecord | None, keep_text: bool
) -> dict[str, Any]:
    """The draft as the physician sees it, then the report as signed (or why signing failed).

    The draft keeps one hash of its whole report body; the signed report, which is what gets
    printed, keeps one per section so a diff names the section that changed.
    """
    if slm is not None:
        service.store_slm_result(rid, slm)
    draft = service.get(rid)
    switch = draft.template_switch
    out: dict[str, Any] = {
        "template": draft.template_id
        if switch is None
        else f"{switch.from_template_id}->{switch.to_template_id}",
        "slm": f"{draft.slm.state.value} filled={draft.slm.filled}",
        "draft": {
            **_readable(draft),
            "sha": {
                "report": _sha(_canon(draft.report.model_dump(mode="json"))),
                **_view_shas(draft),
            },
        },
    }
    try:
        final = service.finalize(rid)
    except FinalizationBlockedError as err:
        out["final"] = {"blocked": [i["code"] for i in err.details["issues"]]}
        printed = draft
    else:
        # signing confirms the suggestions but never changed a nodule's result on these cases:
        # the readable lines stay with the draft, the signed view is covered by its hashes
        out["final"] = {"sha": {**_sections(final), **_view_shas(final)}}
        printed = final
    if keep_text:
        out["printed"] = printed_text(printed)
    return out


def case_snapshot(
    service: ReportService,
    store: SqlStore,
    request: ExtractionRequest,
    case: dict[str, Any],
    keep_text: bool,
) -> dict[str, Any]:
    """Both paths of one case, and the SLM messages the app would send for it."""
    lines = transcript_lines(case)
    out: dict[str, Any] = {"kind": "case", "id": case["id"], "type": case["type"]}
    rid = _dictate(service, store, case, "rules", lines)
    report = store.get_report(rid)
    assert report is not None, case["id"]
    stored = [s.text for s in report.state.transcript]  # the lines as add_segment kept them
    out["slm_messages_sha"] = _sha(_canon(request.messages(slm_input(stored))))
    out["rules"] = _path_snapshot(service, rid, None, keep_text)

    rid = _dictate(service, store, case, "gold_slm", lines)
    digest = transcript_hash(stored)
    assert digest is not None, case["id"]
    gold = SlmRecord(
        transcript_hash=digest,
        model=GOLD_MODEL,
        request_version=request.version,
        extraction=TiradsExtraction.model_validate(case["gold"]),
        finished_at=FIXED_TIME,
        duration_s=0.0,
    )
    out["gold_slm"] = _path_snapshot(service, rid, gold, keep_text)
    return out


def build_golden(cases: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The whole snapshot: the shared record, then one record per case in file order."""
    cases = load_test_cases() if cases is None else cases
    examples = set(example_ids(cases))
    request = app_request()
    service, store = new_service()
    try:
        records = [shared_snapshot(cases)]
        records.extend(
            case_snapshot(service, store, request, c, c["id"] in examples) for c in cases
        )
    finally:
        store.close()
    return records


# -- fixture file and comparison -------------------------------------------------------------


def to_jsonl(records: Iterable[dict[str, Any]]) -> str:
    """One compact JSON object per line, keys sorted (stable diffs)."""
    return "".join(json.dumps(r, sort_keys=True, ensure_ascii=False) + "\n" for r in records)


def read_fixture(path: Path = FIXTURE_PATH) -> list[dict[str, Any]]:
    """The committed snapshot."""
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _leaf_diffs(expected: Any, actual: Any, prefix: str = "") -> list[str]:
    if isinstance(expected, dict) and isinstance(actual, dict):
        out: list[str] = []
        for key in sorted(set(expected) | set(actual)):
            where = f"{prefix}.{key}" if prefix else str(key)
            if key not in actual:
                out.append(f"{where}: missing")
            elif key not in expected:
                out.append(f"{where}: unexpected")
            else:
                out.extend(_leaf_diffs(expected[key], actual[key], where))
        return out
    if expected == actual:
        return []
    if isinstance(expected, list) and isinstance(actual, list):
        size = f" (length {len(expected)} -> {len(actual)})" if len(expected) != len(actual) else ""
        pairs = zip(expected, actual, strict=False)
        first = next((f"[{i}] {e!r} -> {a!r}" for i, (e, a) in enumerate(pairs) if e != a), "")
        return [f"{prefix}: list differs{size}" + (f"; first: {first}" if first else "")]
    return [f"{prefix}: {expected!r} -> {actual!r}"]


def diff_golden(expected: list[dict[str, Any]], actual: list[dict[str, Any]]) -> list[str]:
    """Human-readable differences: one line per differing case id and field."""

    def key(r: dict[str, Any]) -> str:
        return str(r.get("id", "<shared>"))

    exp = {key(r): r for r in expected}
    act = {key(r): r for r in actual}
    out: list[str] = []
    for rid in [*exp, *(k for k in act if k not in exp)]:
        if rid not in act:
            out.append(f"{rid}: missing from the rebuilt snapshot")
        elif rid not in exp:
            out.append(f"{rid}: not in the fixture")
        else:
            out.extend(f"{rid}: {d}" for d in _leaf_diffs(exp[rid], act[rid]))
    return out


def main() -> int:
    """Compare (default), rewrite (--write) or print one case (--show ID)."""
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    ap.add_argument("--write", action="store_true", help="rewrite the fixture")
    ap.add_argument("--show", metavar="CASE_ID", help="print a case's printed text, both paths")
    a = ap.parse_args()
    if a.show:
        case = next(c for c in load_test_cases() if c["id"] == a.show)
        service, store = new_service()
        snap = case_snapshot(service, store, app_request(), case, keep_text=True)
        for path in PATHS:
            head = f"{snap[path]['template']}, SLM {snap[path]['slm']}"
            print(f"=== {a.show} {path} ({head}) final: {snap[path]['final']}")
            print("\n".join([*snap[path]["draft"]["nodules"], *snap[path]["printed"]]))
        return 0
    records = build_golden()
    if a.write:
        FIXTURE_PATH.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE_PATH.write_text(to_jsonl(records), encoding="utf-8", newline="\n")
        print(f"wrote {FIXTURE_PATH.relative_to(REPO_ROOT)}: {len(records) - 1} cases")
        return 0
    diffs = diff_golden(read_fixture(), records)
    print("\n".join(diffs) or "golden snapshot unchanged")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
