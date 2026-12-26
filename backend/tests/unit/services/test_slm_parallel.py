"""Several reports are read at once, up to a limit; one report is never read twice at once."""

import asyncio
import time
from collections.abc import AsyncIterator, Callable, Iterator, Mapping, Sequence
from contextlib import asynccontextmanager
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pydantic import BaseModel, ValidationError

from app.adapters.slm.fake import FakeSlmClient
from app.core.config import Settings
from app.core.errors import SlmTimeoutError
from app.forms.request import ExtractionRequest
from app.main import create_app
from app.schemas.reports import SlmRecord, SlmState
from app.services.rads.base import AnswerSlot, LlmReader
from app.services.seed import PATIENTS
from app.services.slm import SlmRunner

FORM = "test-form"


class _Answer(BaseModel):
    """An empty answer."""


READER = LlmReader(ExtractionRequest("", (), {}, {}, "v1"), AnswerSlot(_Answer))


class BlockingClient:
    """Holds each request until the test releases its text; the text is the last message."""

    model = "blocking"

    def __init__(self) -> None:
        self.started: list[str] = []
        self.active: list[str] = []
        self.most_active = 0
        self.cancelled: list[str] = []
        self.closed_with_active: list[str] | None = None
        self.failures: dict[str, Exception] = {}
        self._gates: dict[str, asyncio.Event] = {}

    def _gate(self, text: str) -> asyncio.Event:
        return self._gates.setdefault(text, asyncio.Event())

    def release(self, *texts: str) -> None:
        for text in texts:
            self._gate(text).set()

    async def complete_json(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: Mapping[str, Any],
        options: Mapping[str, int | float],
    ) -> str:
        text = messages[-1]["content"].splitlines()[-1]
        self.started.append(text)
        self.active.append(text)
        self.most_active = max(self.most_active, len(self.active))
        try:
            await self._gate(text).wait()
        except asyncio.CancelledError:
            self.cancelled.append(text)
            raise
        finally:
            self.active.remove(text)
        if text in self.failures:
            raise self.failures[text]
        return "{}"

    async def aclose(self) -> None:
        self.closed_with_active = list(self.active)


class Harness:
    """A runner on a blocking client, with the results it handed over."""

    def __init__(self, max_parallel: int) -> None:
        self.client = BlockingClient()
        self.results: list[tuple[str, SlmRecord]] = []
        self.unstorable: set[str] = set()
        self.runner = SlmRunner(
            self.client, {FORM: READER}, self.store, debounce_s=0, max_parallel=max_parallel
        )

    def store(self, report_id: str, record: SlmRecord) -> None:
        if report_id in self.unstorable:
            raise RuntimeError("database away")
        self.results.append((report_id, record))

    def submit(self, report_id: str, text: str, delay_s: float = 0.0) -> None:
        """Ask for a run; the text also stands for the transcript's hash."""
        self.runner.submit(report_id, text, text, delay_s, FORM)

    @property
    def done(self) -> list[tuple[str, str]]:
        return [(report_id, record.transcript_hash) for report_id, record in self.results]


async def until(condition: Callable[[], bool]) -> None:
    async with asyncio.timeout(5):
        while not condition():
            await asyncio.sleep(0.001)


async def settle() -> None:
    """Give the runner time to start anything it is going to start."""
    await asyncio.sleep(0.03)


@asynccontextmanager
async def running(max_parallel: int) -> AsyncIterator[Harness]:
    harness = Harness(max_parallel)
    try:
        yield harness
    finally:
        await harness.runner.aclose()


@pytest.mark.anyio
async def test_reports_are_read_at_the_same_time() -> None:
    async with running(4) as h:
        names = ["a", "b", "c", "d"]
        for name in names:
            h.submit(name, name)
        await until(lambda: len(h.client.active) == 4)
        assert all(h.runner.state_of(n, n) is SlmState.RUNNING for n in names)
        h.client.release(*names)
        await until(lambda: len(h.done) == 4)
        assert all(h.runner.state_of(n, n) is None for n in names)


@pytest.mark.anyio
async def test_no_more_than_the_limit_run_and_the_rest_stay_queued() -> None:
    async with running(2) as h:
        for name in ("a", "b", "c"):
            h.submit(name, name)
        await until(lambda: len(h.client.active) == 2)
        await settle()
        assert h.client.started == ["a", "b"]
        assert h.runner.state_of("c", "c") is SlmState.QUEUED
        h.client.release("b")
        await until(lambda: h.client.started == ["a", "b", "c"])
        assert h.runner.state_of("c", "c") is SlmState.RUNNING
        h.client.release("a", "c")
        await until(lambda: len(h.done) == 3)
        assert h.client.most_active == 2


@pytest.mark.anyio
async def test_a_hanging_request_does_not_delay_another_report() -> None:
    async with running(2) as h:
        h.submit("hangs", "hangs")
        h.client.release("b", "c", "d")
        for name in ("b", "c", "d"):
            h.submit(name, name)
        await until(lambda: len(h.done) == 3)
        assert h.client.active == ["hangs"]
        assert h.runner.state_of("hangs", "hangs") is SlmState.RUNNING


@pytest.mark.anyio
async def test_a_report_is_never_read_twice_at_once_and_its_newest_transcript_is_last() -> None:
    async with running(4) as h:
        h.submit("a", "old")
        await until(lambda: h.client.active == ["old"])
        h.submit("a", "newer")
        h.submit("a", "newest")
        h.submit("b", "other")  # another report still gets a free place
        await until(lambda: "other" in h.client.active)
        await settle()
        assert h.client.active == ["old", "other"]
        assert h.runner.state_of("a", "old") is SlmState.RUNNING
        assert h.runner.state_of("a", "newest") is SlmState.QUEUED
        h.client.release("old", "newest")
        await until(lambda: len(h.done) == 2)
        assert h.done == [("a", "old"), ("a", "newest")]
        assert "newer" not in h.client.started


@pytest.mark.anyio
async def test_a_run_waits_for_its_delay_while_others_run() -> None:
    async with running(4) as h:
        h.submit("later", "later", delay_s=0.1)
        h.submit("now", "now")
        await until(lambda: h.client.active == ["now"])
        assert h.runner.state_of("later", "later") is SlmState.QUEUED
        await until(lambda: h.client.active == ["now", "later"])


@pytest.mark.anyio
async def test_a_discarded_run_that_waits_for_a_place_never_starts() -> None:
    async with running(1) as h:
        h.submit("a", "a")
        await until(lambda: h.client.active == ["a"])
        h.submit("b", "b")
        h.runner.discard("b")
        h.client.release("a")
        await until(lambda: len(h.done) == 1)
        await settle()
        assert h.client.started == ["a"]


@pytest.mark.anyio
async def test_failures_free_their_place() -> None:
    async with running(1) as h:
        h.client.failures["a"] = SlmTimeoutError("late")
        h.client.release("a", "b", "c")
        h.unstorable.add("b")
        for name in ("a", "b", "c"):
            h.submit(name, name)
        await until(lambda: len(h.results) == 2)
        assert [(r, rec.error_code) for r, rec in h.results] == [("a", "SLM_TIMEOUT"), ("c", None)]


@pytest.mark.anyio
async def test_closing_stops_every_run_before_the_client() -> None:
    h = Harness(2)
    for name in ("a", "b", "c"):
        h.submit(name, name)
    await until(lambda: len(h.client.active) == 2)
    await h.runner.aclose()
    assert sorted(h.client.cancelled) == ["a", "b"]
    assert h.client.closed_with_active == []
    assert h.results == [] and h.client.started == ["a", "b"]
    names = {task.get_name() for task in asyncio.all_tasks()}
    assert not [name for name in names if name.startswith("slm-")]


# -- the setting ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("backend", "configured", "expected"),
    [("openai", 0, 4), ("ollama", 0, 1), ("openai", 2, 2), ("ollama", 3, 3)],
)
def test_the_limit_follows_the_backend_unless_set(backend, configured, expected) -> None:
    settings = Settings(slm_backend=backend, slm_max_parallel=configured)
    assert settings.slm_parallel_limit == expected


def test_a_negative_limit_is_refused() -> None:
    with pytest.raises(ValidationError):
        Settings(slm_max_parallel=-1)


# -- through the API ------------------------------------------------------------------------
class SlowCaseClient(FakeSlmClient):
    """Never answers the case that says "treo"; answers the others at once."""

    async def complete_json(self, messages, schema, options) -> str:
        if "treo" in messages[-1]["content"]:
            await asyncio.Event().wait()
        return await super().complete_json(messages, schema, options)


@pytest.fixture
def api(store) -> Iterator[TestClient]:
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        slm_debounce_s=0,
        slm_max_parallel=2,
    )
    client = SlowCaseClient('{"nodules": []}')
    with TestClient(create_app(settings=settings, store=store, slm_client=client)) as c:
        yield c


def test_a_case_gets_its_answer_while_another_hangs(api) -> None:
    rids = []
    for text in ("ca này treo", "tuyến giáp bình thường"):
        body = {"patient_id": PATIENTS[0].id, "template_id": "nodule"}
        rid = api.post("/api/v1/reports", json=body).json()["id"]
        api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": text})
        rids.append(rid)
    states: list[str] = []
    for _ in range(200):
        states = [api.get(f"/api/v1/reports/{r}").json()["slm"]["state"] for r in rids]
        if states[1] == "ready":
            break
        time.sleep(0.02)
    assert states == ["running", "ready"]
