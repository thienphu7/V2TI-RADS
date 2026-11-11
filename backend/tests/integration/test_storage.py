"""SqlStore and the migrations, on SQLite and on PostgreSQL.

The PostgreSQL runs need V2T_TEST_DATABASE_URL (CI starts a postgres service). Each run works in
its own throwaway schema, so the development database can be used safely:
  V2T_TEST_DATABASE_URL=postgresql+psycopg://voice2tirads:<password>@127.0.0.1:5432/voice2tirads
"""

import os
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from sqlalchemy import create_engine, inspect, text

from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.adapters.storage.tables import metadata
from app.core.config import Settings
from app.manage import reset_demo
from app.schemas.reports import StoredReport
from app.services.reports import ReportService, load_builtin_templates
from app.services.seed import PATIENTS

PG_URL = os.environ.get("V2T_TEST_DATABASE_URL", "")


@pytest.fixture(params=["sqlite", "postgres"])
def bare_store(request: pytest.FixtureRequest) -> Iterator[SqlStore]:
    """An empty, unmigrated database."""
    if request.param == "sqlite":
        db = SqlStore.from_url("sqlite://")
        yield db
        db.close()
        return
    if not PG_URL:
        pytest.skip("set V2T_TEST_DATABASE_URL to run on PostgreSQL")
    schema = f"test_{uuid.uuid4().hex[:12]}"
    admin = create_engine(PG_URL)
    with admin.begin() as conn:
        conn.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_engine(PG_URL, connect_args={"options": f"-csearch_path={schema}"})
    db = SqlStore(engine)
    try:
        yield db
    finally:
        db.close()
        with admin.begin() as conn:
            conn.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        admin.dispose()


@pytest.fixture
def db(bare_store: SqlStore) -> SqlStore:
    migrations.upgrade(bare_store.engine)
    for p in PATIENTS:
        bare_store.save_patient(p)
    return bare_store


def _report(service: ReportService) -> StoredReport:
    from app.schemas.reports import ReportCreate

    created = service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule"))
    stored = service._store.get_report(created.id)
    assert stored is not None
    return stored


def test_migrations_match_the_tables(bare_store: SqlStore) -> None:
    migrations.upgrade(bare_store.engine)
    assert migrations.current_revision(bare_store.engine) == migrations.head_revision()
    with bare_store.engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), metadata)
    assert diff == []


def test_downgrade_removes_every_table(bare_store: SqlStore) -> None:
    migrations.upgrade(bare_store.engine)
    migrations.downgrade(bare_store.engine, "base")
    names = set(inspect(bare_store.engine).get_table_names()) - {"alembic_version"}
    assert names == set()


def test_check_up_to_date_refuses_an_unmigrated_database(bare_store: SqlStore) -> None:
    with pytest.raises(RuntimeError, match="make migrate"):
        migrations.check_up_to_date(bare_store.engine)


def test_patients_round_trip_and_upsert(db: SqlStore) -> None:
    assert [p.full_name for p in db.list_patients()] == sorted(p.full_name for p in PATIENTS)
    renamed = PATIENTS[0].model_copy(update={"full_name": "Đổi Tên"})
    db.save_patient(renamed)
    assert db.get_patient(renamed.id) == renamed
    assert len(db.list_patients()) == len(PATIENTS)
    assert db.get_patient("missing") is None


def test_reports_are_listed_newest_first(db: SqlStore, rules) -> None:
    service = ReportService(db, rules, load_builtin_templates("data/templates"))
    first, second = _report(service), _report(service)
    first.updated_at = datetime.now(UTC) + timedelta(hours=1)
    db.save_report(first)
    assert [r.id for r in db.list_reports()] == [first.id, second.id]
    assert db.count_reports() == 2
    assert db.get_report(first.id) == first


def test_events_newest_first_with_utc_times(db: SqlStore, rules) -> None:
    report = _report(ReportService(db, rules, load_builtin_templates("data/templates")))
    db.add_event(report.id, "a", "first", {"at": datetime(2026, 1, 1, tzinfo=UTC)})
    db.add_event(report.id, "b", "second")
    events = db.list_events(report.id)
    assert [e.summary for e in events][:2] == ["second", "first"]
    assert all(e.at.tzinfo is not None for e in events)


def test_templates_keep_key_order_and_can_be_deleted(db: SqlStore) -> None:
    builtin = next(iter(load_builtin_templates("data/templates").values()))
    phrases = {"z": "cuối", "a": "đầu", "m": "giữa"}
    tpl = builtin.model_copy(update={"id": "custom-1", "builtin": False, "phrases": phrases})
    db.save_template(tpl)
    db.save_template(tpl.model_copy(update={"name": "Mẫu riêng"}))
    [stored] = db.list_templates()
    assert stored.name == "Mẫu riêng"
    assert list(stored.phrases) == ["z", "a", "m"]
    db.delete_template(tpl.id)
    assert db.list_templates() == []


def test_reset_demo_restores_the_demo_cases(bare_store: SqlStore) -> None:
    settings = Settings(templates_dir="data/templates")
    reset_demo(bare_store, settings)
    seeded = bare_store.count_reports()
    assert seeded > 0
    bare_store.add_event(bare_store.list_reports()[0].id, "x", "extra")
    reset_demo(bare_store, settings)
    assert bare_store.count_reports() == seeded
    assert len(bare_store.list_patients()) == len(PATIENTS)
