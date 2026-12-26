"""Reports saved by earlier versions still read back exactly as they did.

``fixtures/stored_reports.jsonl`` holds rows of the ``reports`` table as the version of
2026-12-22 wrote them, with the view it gave for each. Never regenerate it to make a test pass:
databases in use hold rows like these. The ``legacy`` rows lack the keys added since the first
release (form, template copy, kept extraction and view), as rows signed back then do.
"""

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import insert

from app.adapters.storage.sql import SqlStore
from app.adapters.storage.tables import reports
from app.schemas.reports import StoredReport
from tests.golden import make_lungrads_golden as lung
from tests.golden import make_tirads_golden as tirads

FIXTURE = Path(__file__).parents[2] / "fixtures" / "stored_reports.jsonl"
ROWS = {row["name"]: row for row in tirads.read_fixture(FIXTURE)}


def insert_row(store: SqlStore, body: dict[str, Any]) -> None:
    """Write the row as it is in the database, without going through today's models."""
    report = StoredReport.model_validate(body)
    with store.engine.begin() as conn:
        conn.execute(
            insert(reports).values(
                id=report.id,
                patient_id=report.patient_id,
                status=report.status.value,
                updated_at=report.updated_at,
                body=body,
            )
        )


# Rebuilt reports whose text was corrected on purpose (design of 2026-12-24, A6): S was on, and the
# line still said that nothing significant was seen. An open draft is always rebuilt. The legacy row
# is made up: signed views are kept since before the first Lung-RADS report could be signed.
REBUILT = {"lungrads_draft", "lungrads_legacy_finalized"}
# Keys added to the Lung-RADS result since the fixture, with the value an old row reads as.
ADDED_LUNG_KEYS = {"follow_up_type": None, "follow_up_type_derived": False, "awaiting_review": []}


def corrected(view: dict[str, Any]) -> dict[str, Any]:
    """The view as it was, with the S line asking for the finding instead of denying it."""
    view = copy.deepcopy(view)
    spans = [sp for s in view["report"]["sections"] for x in s["lines"] for sp in x["spans"]]
    (denied,) = [sp for sp in spans if sp["default_key"] == "conclusion_other"]
    denied.update(
        default_key=None,
        field="incidental.description",
        status="missing",
        text="[mô tả bất thường?]",
    )
    unconfirmed = view["report"]["defaults_in_use"]
    if "conclusion_other" in unconfirmed:
        unconfirmed.remove("conclusion_other")
        for issue in [*view["issues"], *view["checklist"]]:
            issue["message"] = issue["message"].replace(", bất thường khác", "")
    return view


def with_lymph_impression(view: dict[str, Any]) -> dict[str, Any]:
    """The draft as it was, with the impression after the lymph node's description (2026-12-26)."""
    view = copy.deepcopy(view)
    lines = [
        line["spans"]
        for section in view["report"]["sections"]
        for line in section["lines"]
        if line["spans"][-1]["field"] == "lymph.left.description"
    ]
    assert len(lines) == 2  # the findings and the conclusion
    for spans in lines:
        described = spans[-1]
        space = {**described, "text": " ", "status": "text", "field": None}
        label = "Cần phân biệt hạch viêm / hạch bệnh lý."
        spans += [space, {**described, "text": label, "field": "lymph.left.status"}]
    return view


@pytest.mark.parametrize("name", ROWS)
def test_a_stored_report_reads_as_it_did(name: str) -> None:
    service, store = lung.new_service()
    try:
        insert_row(store, ROWS[name]["body"])
        # the app runs these three at every start (app/main.py)
        service.freeze_legacy_finalized_templates()
        service.freeze_legacy_finalized_extractions()
        service.freeze_legacy_finalized_views()

        view = service.get(ROWS[name]["body"]["id"]).model_dump(mode="json")
    finally:
        store.close()

    view.pop("version")  # the API gives the version since 2026-12-26; the content is what must stay
    then = corrected(ROWS[name]["view"]) if name in REBUILT else ROWS[name]["view"]
    if name == "tirads_draft":  # signed reports, the legacy one too, keep their text
        then = with_lymph_impression(then)
    # a field added to the form since then shows as empty: an addition, not a change
    added = {k for k in view["fields"].keys() - then["fields"].keys()}
    assert all(view["fields"].pop(k)["value"] is None for k in added)
    new = {k: (view["lungrads"] or {}).pop(k, v) for k, v in ADDED_LUNG_KEYS.items()}
    if name == "lungrads_finalized":
        assert new == ADDED_LUNG_KEYS  # the signed view is shown as kept, not computed again
    assert not tirads.diff_golden([{"id": name, **then}], [{"id": name, **view}])


@pytest.mark.parametrize("name", [n for n in ROWS if "legacy" not in n])
def test_a_stored_report_keeps_its_keys(name: str) -> None:
    """Saving a report again writes the same document, so an older version can still read it."""
    body = ROWS[name]["body"]

    saved = StoredReport.model_validate(body).model_dump(mode="json")

    kept = (saved["state"].get("finalized_view") or {}).get("lungrads") or {}
    for key, empty in ADDED_LUNG_KEYS.items():  # an older version ignores them
        assert kept.pop(key, empty) == empty
    assert json.loads(json.dumps(saved)) == body


@pytest.mark.parametrize("name", [n for n in ROWS if n.startswith("lungrads")])
def test_a_2022_report_is_unchanged_when_only_2026_is_offered(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """It keeps its form, its table and its wording; only new cases take the offered version."""
    then = lung_view_of(name)
    monkeypatch.setattr(lung, "FORMS", ["tirads-acr-2017", "lungrads-2026"])

    now = lung_view_of(name)

    assert now["form_id"] == "lungrads-2022"
    assert now["lungrads"]["rules_version"] == "ACR-LungRADS-v2022"
    assert "phiên bản 2022" in json.dumps(now["report"], ensure_ascii=False)
    assert now == then


def lung_view_of(name: str) -> dict[str, Any]:
    service, store = lung.new_service()
    try:
        insert_row(store, ROWS[name]["body"])
        view: dict[str, Any] = service.get(ROWS[name]["body"]["id"]).model_dump(mode="json")
        return view
    finally:
        store.close()
