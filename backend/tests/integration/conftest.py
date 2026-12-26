"""A store on SQLite and on PostgreSQL, each in a throwaway database or schema."""

import os
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, text

from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.services.seed import PATIENTS

PG_URL = os.environ.get("V2R_TEST_DATABASE_URL", "")


@pytest.fixture(params=["sqlite", "postgres"])
def bare_store(request: pytest.FixtureRequest) -> Iterator[SqlStore]:
    """An empty, unmigrated database."""
    if request.param == "sqlite":
        db = SqlStore.from_url("sqlite://")
        yield db
        db.close()
        return
    if not PG_URL:
        pytest.skip("set V2R_TEST_DATABASE_URL to run on PostgreSQL")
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
