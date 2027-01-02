"""Dictation WebSocket in ``accurate`` mode, the ElevenLabs API (ADR 0011): one call per pass."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.adapters.asr.elevenlabs import Line
from app.adapters.asr.fake import FakeAsrEngine
from app.core.config import Settings
from app.core.errors import AsrCloudError
from app.main import create_app
from app.schemas.asr import EngineMode
from app.services.asr_engines import AsrEngineManager, EngineSlot
from tests.conftest import TEST_USER
from tests.helpers import utterance

API = "/api/v1"


class FakeCloud(FakeAsrEngine):
    name = "fake-cloud"
    is_cloud = True

    def __init__(self, fail: bool = False) -> None:
        super().__init__()
        self.fail = fail
        self.calls = 0
        self.terms: Sequence[str] | None = None

    async def transcribe_lines(
        self, audio: bytes, sample_rate_hz: int, terms: Sequence[str] | None = None
    ) -> list[Line]:
        self.calls += 1
        self.terms = terms
        if self.fail:
            raise AsrCloudError("down")
        first = Line("Thùy phải 1/3 dưới có nhân đặc giảm âm.", 0.2, 2.0)
        return [first, Line("Bờ đều.", 2.5, 3.0)]


@contextmanager
def cloud_client(store, cloud: FakeCloud, local: FakeAsrEngine | None) -> Iterator[TestClient]:
    slots = [
        EngineSlot(EngineMode.ACCURATE, "Cloud", "fake-cloud", "API", lambda: cloud, cloud=True)
    ]
    if local is not None:
        slots.append(EngineSlot(EngineMode.FAST, "Fake", "fake", "CPU", lambda: local))
    engines = AsrEngineManager(slots, EngineMode.ACCURATE)
    settings = Settings(
        seed_demo=False,
        ui_dir="__none__",
        slm_backend="off",
        env="dev",
        signup_code="",
        forms="tirads-acr-2017,lungrads-2022",
        auth_scrypt_n=2**4,
    )
    with TestClient(create_app(settings=settings, store=store, engines=engines)) as c:
        assert c.post(f"{API}/auth/users", json=TEST_USER).status_code == 201
        yield c


def dictate(client: TestClient, rid: str, commands: str = "off") -> list[dict]:
    with client.websocket_connect(f"{API}/reports/{rid}/dictation") as ws:
        first = ws.receive_json()
        assert first["state"] == "listening" and first["commands"] == commands
        ws.send_bytes(utterance(1.2))
        ws.send_text('{"type": "stop"}')
        messages = []
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] == "state" and msg["state"] == "stopped":
                return messages


def new_case(client: TestClient, **form: str) -> str:
    body = {"patient_id": "p-demo-01", "template_id": "nodule", **form}
    r = client.post(f"{API}/reports", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_a_cloud_pass_is_sent_once_at_stop_and_stored_line_by_line(store) -> None:
    cloud = FakeCloud()
    with cloud_client(store, cloud, FakeAsrEngine()) as client:
        rid = new_case(client)
        messages = dictate(client, rid)
        assert cloud.calls == 1
        states = [m["state"] for m in messages if m["type"] == "state"]
        assert states == ["transcribing", "stopped"]
        assert not any(m["type"] == "partial" for m in messages)
        finals = [m["segment"] for m in messages if m["type"] == "final"]
        assert [f["text"] for f in finals] == ["Thùy phải 1/3 dưới có nhân đặc giảm âm.", "Bờ đều."]
        assert finals[0]["engine"] == "fake-cloud"


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_a_failed_cloud_call_is_decoded_by_the_local_engine(store) -> None:
    local = FakeAsrEngine("thùy phải có nhân đặc giảm âm bờ đều")
    with cloud_client(store, FakeCloud(fail=True), local) as client:
        client.put(f"{API}/asr/active-engine", json={"mode": "fast"})  # loads the local engine
        client.put(f"{API}/asr/active-engine", json={"mode": "accurate"})
        rid = new_case(client)
        messages = dictate(client, rid)
        states = [m["state"] for m in messages if m["type"] == "state"]
        assert states[:2] == ["transcribing", "fallback"]
        stored = client.get(f"{API}/reports/{rid}").json()["transcript"]
        assert stored and stored[0]["engine"] == "fake"


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_a_failed_cloud_call_without_local_engine_reports_it(store) -> None:
    with cloud_client(store, FakeCloud(fail=True), None) as client:
        rid = new_case(client)
        messages = dictate(client, rid)
        errors = [m for m in messages if m["type"] == "error"]
        assert [e["code"] for e in errors] == ["ASR_CLOUD_FAILED"]
        assert client.get(f"{API}/reports/{rid}").json()["transcript"] == []


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_the_engine_is_told_the_words_of_the_form_dictated(store) -> None:
    cloud = FakeCloud()
    with cloud_client(store, cloud, FakeAsrEngine()) as client:
        dictate(client, new_case(client))
        assert cloud.terms is not None and "tirads" in cloud.terms
        lung = {"template_id": "lungrads-nodule", "form_id": "lungrads-2022"}
        dictate(client, new_case(client, **lung))
        assert "nốt kính mờ" in cloud.terms and "tirads" not in cloud.terms


class ListeningLocal(FakeAsrEngine):
    """Keeps the words it was told to expect."""

    def __init__(self) -> None:
        super().__init__()
        self.terms: Sequence[str] | None = None

    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        self.terms = terms
        return await super().transcribe(audio, sample_rate_hz)


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
@pytest.mark.parametrize("fast", [True, False], ids=["fast mode", "stands in for the API"])
def test_the_local_engine_is_told_the_words_of_the_form_dictated(store, fast: bool) -> None:
    local = ListeningLocal()
    with cloud_client(store, FakeCloud(fail=True), local) as client:
        client.put(f"{API}/asr/active-engine", json={"mode": "fast"})  # loads the local engine
        if not fast:
            client.put(f"{API}/asr/active-engine", json={"mode": "accurate"})
        commands = "on" if fast else "off"
        dictate(client, new_case(client), commands)
        assert local.terms is not None and "tirads" in local.terms
        lung = {"template_id": "lungrads-nodule", "form_id": "lungrads-2022"}
        dictate(client, new_case(client, **lung), commands)
        assert "nốt kính mờ" in local.terms and "tirads" not in local.terms
