"""Reports saved by earlier versions still read back exactly as they did.

``fixtures/stored_reports.jsonl`` holds rows of the ``reports`` table as the version of
2026-12-22 wrote them, with the view it gave for each. Never regenerate it to make a test pass:
databases in use hold rows like these. The ``legacy`` rows lack the keys added since the first
release (form, template copy, kept extraction and view), as rows signed back then do.
"""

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

    assert not tirads.diff_golden([{"id": name, **ROWS[name]["view"]}], [{"id": name, **view}])


@pytest.mark.parametrize("name", [n for n in ROWS if "legacy" not in n])
def test_a_stored_report_keeps_its_keys(name: str) -> None:
    """Saving a report again writes the same document, so an older version can still read it."""
    body = ROWS[name]["body"]

    saved = StoredReport.model_validate(body).model_dump(mode="json")

    assert json.loads(json.dumps(saved)) == body
