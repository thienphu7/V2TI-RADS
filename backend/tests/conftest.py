from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager

import pytest
from fastapi.testclient import TestClient

from app.adapters.asr.fake import FakeAsrEngine
from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.core.config import Settings
from app.main import create_app
from app.schemas.asr import EngineMode
from app.services.asr_engines import AsrEngineManager, EngineSlot
from app.services.reports import ReportService, load_builtin_templates, load_rules
from app.services.seed import PATIENTS

TEST_USER = {"username": "bs.test", "full_name": "Bác sĩ Thử Nghiệm", "password": "mat-khau-thu-1"}


def decide_voice_consent(client: TestClient, **decisions: str):
    """Answer the voice-data notice as the signed-in user, e.g. voice_profile="granted"."""
    sha = client.get("/api/v1/consents/voice").json()["notice"]["sha256"]
    return client.post(
        "/api/v1/consents/voice", json={"notice_sha256": sha, "decisions": decisions}
    )


@pytest.fixture
def rules():
    return load_rules()


@pytest.fixture
def store() -> Iterator[SqlStore]:
    # in-memory SQLite built by the real migrations; tests/integration/test_postgres.py runs the
    # same store on PostgreSQL when V2T_TEST_DATABASE_URL is set (CI does)
    db = SqlStore.from_url("sqlite://")
    migrations.upgrade(db.engine)
    for p in PATIENTS:
        db.save_patient(p)
    yield db
    db.close()


@pytest.fixture
def service(store, rules) -> ReportService:
    return ReportService(store, rules, load_builtin_templates("data/templates"))


@pytest.fixture
def fake_engine() -> FakeAsrEngine:
    return FakeAsrEngine("thùy phải 1/3 dưới có nhân đặc giảm âm bờ đều")


@pytest.fixture
def make_client(store) -> Callable[..., AbstractContextManager[TestClient]]:
    """A running app on ``store`` with one fake ASR engine, signed in as a physician.

    ``preload=False`` leaves the engine unloaded. ``signed_in=False`` turns sign-in off, for a
    second app on a store whose test user already exists. ``forms`` overrides V2T_FORMS.
    """

    @contextmanager
    def make(
        engine: FakeAsrEngine,
        *,
        preload: bool = True,
        signed_in: bool = True,
        forms: str = "tirads-acr-2017",
    ) -> Iterator[TestClient]:
        engines = AsrEngineManager(
            [
                EngineSlot(
                    mode=EngineMode.FAST,
                    label="Fake",
                    model="fake",
                    device="CPU",
                    factory=lambda: engine,
                )
            ],
            EngineMode.FAST,
        )
        settings = Settings(
            auth_required=signed_in,
            seed_demo=False,
            asr_preload=preload,
            ui_dir="__none__",
            slm_backend="off",
            env="dev",
            signup_code="",
            auth_scrypt_n=2**4,  # the real work factor would add seconds to every test
            forms=forms,
        )
        with TestClient(create_app(settings=settings, store=store, engines=engines)) as c:
            if signed_in:
                # signed in as a physician; tests of the sign-in itself clear c.cookies
                r = c.post("/api/v1/auth/users", json=TEST_USER)
                assert r.status_code == 201, r.text
            yield c

    return make


@pytest.fixture
def client(make_client, fake_engine) -> Iterator[TestClient]:
    with make_client(fake_engine) as c:
        yield c
