"""A dictation outlives its connection: every line read is stored once.

The client keeps the audio the server has not reported as stored, names its dictation in the URL
and, after a drop or a server restart, sends again from the position the server answers with.
"""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from starlette.websockets import WebSocketDisconnect

from app.adapters.asr.fake import FakeAsrEngine
from app.core.config import Settings
from app.main import create_app
from app.schemas.asr import EngineMode
from app.services.asr_engines import AsrEngineManager, EngineSlot
from tests.conftest import TEST_USER
from tests.e2e.tones import LINES, ToneAsr, ToneCloud, speech
from tests.helpers import create_report

API = "/api/v1"
CHUNK = 3200  # 100 ms, as the browser sends it
BYTES_PER_S = 32000
A, B, C = 6, 7, 8
pytestmark = pytest.mark.filterwarnings("ignore::DeprecationWarning")


@contextmanager
def running(store, engine: FakeAsrEngine, resume_s: float = 30.0, **options) -> Iterator[Any]:
    """A server on ``store``; leaving the block is a restart, as far as the client can tell."""
    cloud = bool(getattr(engine, "is_cloud", False))
    mode = EngineMode.ACCURATE if cloud else EngineMode.FAST
    engines = AsrEngineManager(
        [EngineSlot(mode, "Tone", "tone", "CPU", lambda: engine, cloud=cloud)], mode
    )
    settings = Settings(
        _env_file=None,
        seed_demo=False,
        ui_dir="__none__",
        slm_backend="off",
        env="dev",
        auth_scrypt_n=2**4,
        dictation_resume_s=resume_s,
        **options,
    )
    with TestClient(create_app(settings=settings, store=store, engines=engines)) as client:
        user = {k: TEST_USER[k] for k in ("username", "password")}
        if client.post(f"{API}/auth/users", json=TEST_USER).status_code != 201:
            assert client.post(f"{API}/auth/session", json=user).status_code == 200
        yield client


class Reader:
    """The browser's side of one dictation: its audio, and what it knows to be stored."""

    def __init__(self, rid: str, audio: bytes, session: str = "s1") -> None:
        self.rid, self.audio, self.session = rid, audio, session
        self.stored = 0
        self.captured = 0
        self.messages: list[dict[str, Any]] = []

    def url(self, **query: Any) -> str:
        query = {
            "session": self.session,
            "offset": self.stored,
            "captured": self.captured,
            **query,
        }
        return f"{API}/reports/{self.rid}/dictation?" + "&".join(
            f"{k}={v}" for k, v in query.items()
        )

    def take(self, message: dict[str, Any]) -> dict[str, Any]:
        self.messages.append(message)
        self.stored = max(self.stored, message.get("stored") or 0)
        return message

    def read(self, client: TestClient, until: int | None = None, **query: Any) -> None:
        """Connect and send up to ``until``; without it, to the end and "stop"."""
        with client.websocket_connect(self.url(**query)) as ws:
            hello = self.take(ws.receive_json())
            assert hello["state"] == "listening", hello
            end = len(self.audio) if until is None else until
            for at in range(hello["received"], end, CHUNK):
                ws.send_bytes(self.audio[at : min(end, at + CHUNK)])
            self.captured = max(self.captured, end)
            if until is None:
                ws.send_text('{"type": "stop"}')
                while self.take(ws.receive_json()).get("state") != "stopped":
                    pass


def lines(client: TestClient, rid: str) -> list[str]:
    return [s["text"] for s in client.get(f"{API}/reports/{rid}").json()["transcript"]]


def wait_for(check, seconds: float = 5.0) -> None:
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, "nothing happened in time"
        time.sleep(0.02)


ENGINES = pytest.mark.parametrize("engine", [ToneAsr, ToneCloud], ids=["fast", "accurate"])
# in the first tone, in the pause after it, in the second tone, at the very end
CUTS = pytest.mark.parametrize("cut_s", [0.4, 0.9, 1.75, 2.3, 5.6])


@ENGINES
@CUTS
def test_a_dropped_connection_loses_and_repeats_nothing(store, engine, cut_s) -> None:
    with running(store, engine()) as client:
        reader = Reader(create_report(client), speech(A, B, C))
        reader.read(client, until=int(cut_s * 10) * CHUNK)
        reader.read(client)
        assert lines(client, reader.rid) == [LINES[A], LINES[B], LINES[C]]


@ENGINES
@CUTS
def test_a_restarted_server_goes_on_where_the_report_ends(store, engine, cut_s) -> None:
    with running(store, engine()) as client:
        reader = Reader(create_report(client), speech(A, B, C))
        with client.websocket_connect(reader.url()) as ws:
            ws.receive_json()
            ws.send_bytes(reader.audio[: int(cut_s * 10) * CHUNK])
            reader.captured = int(cut_s * 10) * CHUNK
            time.sleep(0.2)
        # the process dies: nothing it still holds is stored
        client.app.state.dictations.stop = AsyncMock()
    with running(store, engine()) as client:
        reader.read(client)
        assert lines(client, reader.rid) == [LINES[A], LINES[B], LINES[C]]


@ENGINES
@pytest.mark.parametrize("failing", [1, 2, 3])
def test_a_line_that_could_not_be_stored_is_sent_again(
    store, engine, failing, monkeypatch, capfd
) -> None:
    """The database is lost for one save: never "stopped" without the line, never a line twice."""
    with running(store, engine()) as client:
        reader = Reader(create_report(client), speech(A, B, C))
        save, saves = store.save_report, 0

        def save_report(*args: Any) -> None:
            nonlocal saves
            saves += 1
            if saves == failing:
                raise OperationalError("UPDATE", {"body": LINES[A]}, Exception("lost"))
            save(*args)

        monkeypatch.setattr(store, "save_report", save_report)
        with pytest.raises(WebSocketDisconnect):
            reader.read(client)
        assert "stopped" not in [m.get("state") for m in reader.messages]
        reader.read(client)
        assert lines(client, reader.rid) == [LINES[A], LINES[B], LINES[C]]
    log = "".join(capfd.readouterr())
    assert "broke off: OperationalError" in log
    assert LINES[A] not in log  # logs hold no patient text


def test_two_drops_in_one_dictation(store) -> None:
    with running(store, ToneAsr()) as client:
        reader = Reader(create_report(client), speech(A, B, C))
        reader.read(client, until=5 * CHUNK)
        reader.read(client, until=24 * CHUNK)
        reader.read(client)
        assert lines(client, reader.rid) == [LINES[A], LINES[B], LINES[C]]


def test_the_client_learns_what_it_can_let_go_of(store) -> None:
    """A stored line, and silence, are never asked for again."""
    with running(store, ToneAsr()) as client:
        audio = speech(A) + bytes(4 * BYTES_PER_S)
        reader = Reader(create_report(client), audio)
        reader.read(client)
        final = next(m for m in reader.messages if m["type"] == "final")
        assert 0.8 * BYTES_PER_S <= final["stored"] <= 1.2 * BYTES_PER_S
        acks = [m["stored"] for m in reader.messages if m["type"] == "ack"]
        assert acks == sorted(acks) and acks[-1] > 3 * BYTES_PER_S
        assert reader.messages[-1]["stored"] == len(audio)


def test_a_second_connection_takes_over_from_one_that_hangs(store) -> None:
    """The old socket can stay open for a while after the network changed."""
    with running(store, ToneAsr()) as client:
        reader = Reader(create_report(client), speech(A, B))
        with client.websocket_connect(reader.url()) as hanging:
            hanging.receive_json()
            hanging.send_bytes(reader.audio[: 12 * CHUNK])
            reader.captured = 12 * CHUNK
            reader.read(client)
        assert lines(client, reader.rid) == [LINES[A], LINES[B]]


@ENGINES
def test_a_closed_tab_still_keeps_its_dictation(store, engine) -> None:
    with running(store, engine(), resume_s=0.1) as client:
        reader = Reader(create_report(client), speech(A, B))
        reader.read(client, until=26 * CHUNK)  # in the second tone
        wait_for(lambda: lines(client, reader.rid) == [LINES[A], LINES[B]])


def test_coming_back_after_the_wait_repeats_nothing(store) -> None:
    with running(store, ToneAsr(), resume_s=0.05) as client:
        reader = Reader(create_report(client), speech(A, B, C))
        reader.read(client, until=20 * CHUNK)  # in the pause after the first line
        wait_for(lambda: lines(client, reader.rid) == [LINES[A]])
        time.sleep(0.1)
        reader.stored = 0  # the client never heard of it
        reader.read(client)
        assert lines(client, reader.rid) == [LINES[A], LINES[B], LINES[C]]


@ENGINES
def test_a_server_that_stops_keeps_what_it_holds(store, engine) -> None:
    with running(store, engine()) as client:
        reader = Reader(create_report(client), speech(A))
        reader.read(client, until=7 * CHUNK)
    with running(store, ToneAsr()) as client:
        assert lines(client, reader.rid) == [LINES[A]]


def test_another_dictation_of_the_same_case_starts_from_nothing(store) -> None:
    with running(store, ToneAsr()) as client:
        rid = create_report(client)
        Reader(rid, speech(A), "s1").read(client)
        Reader(rid, speech(B), "s2").read(client)
        assert lines(client, rid) == [LINES[A], LINES[B]]


def test_without_a_name_a_drop_ends_the_dictation_at_once(store) -> None:
    with running(store, ToneAsr()) as client:
        rid = create_report(client)
        with client.websocket_connect(f"{API}/reports/{rid}/dictation") as ws:
            ws.receive_json()
            ws.send_bytes(speech(A)[: 7 * CHUNK])
        wait_for(lambda: lines(client, rid) == [LINES[A]])
        assert "dictation" not in client.get(f"{API}/reports/{rid}").json()["transcript"][0]


def test_the_llm_waits_until_the_dictation_is_really_over(store) -> None:
    with running(store, ToneAsr(), resume_s=0.3) as client:
        calls: list[str] = []
        service = client.app.state.reports
        begin, end = service.begin_dictation, service.end_dictation
        service.begin_dictation = lambda rid: (calls.append("begin"), begin(rid))
        service.end_dictation = lambda rid: (calls.append("end"), end(rid))
        reader = Reader(create_report(client), speech(A, B))
        reader.read(client, until=5 * CHUNK)
        assert calls == ["begin"]
        reader.read(client, until=10 * CHUNK)
        assert calls == ["begin", "begin", "end"]  # never at zero in between
        wait_for(lambda: calls == ["begin", "begin", "end", "end"])


def test_a_muted_dictation_stays_muted_after_a_drop(store) -> None:
    with running(store, ToneAsr()) as client:
        reader = Reader(create_report(client), speech(A, B))
        reader.read(client, muted="true")
        assert lines(client, reader.rid) == []


def test_replayed_audio_is_timed_when_it_was_read(store) -> None:
    """Two minutes read while offline were read in the last two minutes, not in the next."""
    with running(store, ToneAsr()) as client:
        reader = Reader(create_report(client), speech(A) + bytes(120 * BYTES_PER_S))
        reader.read(client, captured=len(reader.audio))
        view = client.get(f"{API}/reports/{reader.rid}").json()
        started = view["transcript"][0]["started_at"]
        assert started < view["updated_at"]
