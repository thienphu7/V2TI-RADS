import asyncio
import json
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.adapters.asr.fake import FakeAsrEngine
from app.adapters.slm.fake import FakeSlmClient
from app.adapters.slm.ollama import OllamaClient
from app.adapters.storage.tables import report_events
from app.core.config import Settings
from app.core.errors import SlmModelMissingError, SlmUnavailableError
from app.forms.tirads import get_ontology
from app.forms.tirads.prompt import extraction_request
from app.main import create_app
from app.schemas.asr import EngineMode
from app.schemas.extraction import (
    EchogenicFociField,
    Location,
    MarginField,
    Nodule,
    NoduleSize,
    TiradsExtraction,
)
from app.services.asr_engines import AsrEngineManager, EngineSlot
from app.services.seed import PATIENTS
from tests.helpers import utterance

ASR_LINE = (
    "tùy phải 1/3 giữa có nhân đặc giảm âm trục song song đốm vôi thô kích thước 12 nhân 11 nhân 9"
)
# the same line as the SLM reads it: the app's number reader, as the rules read it
ASR_LINE_READ = (
    "tùy phải 1 phần 3 giữa có nhân đặc giảm âm trục song song đốm vôi thô kích thước 12 nhân 11 "
    "nhân 9"
)
SLM_ANSWER = TiradsExtraction(
    nodules=[
        Nodule(
            nodule_id=1,
            location=Location(lobe="right", segment="middle"),
            size=NoduleSize(length_mm=12, width_mm=11, ap_mm=9),
            margin=MarginField(value="smooth"),
            echogenic_foci=EchogenicFociField(value=["macrocalcifications"]),
        )
    ]
).model_dump_json()


def make_client(store, slm_client, sole: bool = True) -> Iterator[TestClient]:
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        slm_debounce_s=0,
        slm_sole_source=sole,
    )
    with TestClient(create_app(settings=settings, store=store, slm_client=slm_client)) as c:
        yield c


@pytest.fixture
def fake() -> FakeSlmClient:
    return FakeSlmClient(SLM_ANSWER)


@pytest.fixture
def api(store, fake) -> Iterator[TestClient]:
    yield from make_client(store, fake)


def new_case(c: TestClient) -> str:
    r = c.post("/api/v1/reports", json={"patient_id": PATIENTS[0].id, "template_id": "nodule"})
    return r.json()["id"]


def wait_slm(c: TestClient, rid: str) -> dict:
    for _ in range(200):
        view = c.get(f"/api/v1/reports/{rid}").json()
        if view["slm"]["state"] in ("ready", "error"):
            return view
        time.sleep(0.02)
    raise AssertionError(f"SLM never finished: {view['slm']}")


def test_slm_fills_findings_the_rules_missed(store, fake) -> None:
    for api in make_client(store, fake, sole=False):
        _fills_findings_the_rules_missed(api, fake)


def _fills_findings_the_rules_missed(api, fake) -> None:
    rid = new_case(api)
    first = api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE}).json()
    assert first["slm"]["state"] in ("queued", "running")
    assert first["fields"]["nodules.1.echogenic_foci"]["value"] is None
    view = wait_slm(api, rid)
    foci = view["fields"]["nodules.1.echogenic_foci"]
    assert foci["value"] == ["macrocalcifications"]
    assert foci["status"] == "suggested"
    assert foci["evidence"]["source"] == "slm"
    assert view["fields"]["nodules.1.margin"]["value"] == "smooth"
    assert view["slm"]["filled"] >= 2
    assert view["slm"]["request_version"] == extraction_request(get_ontology()).version
    # the rule engine scores the merged findings; the SLM never sets a level
    assert view["nodules"][0]["assessment"]["tr_status"] == "complete"
    assert fake.calls[0][-1]["content"].endswith(ASR_LINE_READ)
    kinds = [e["kind"] for e in api.get(f"/api/v1/reports/{rid}/events").json()]
    assert "slm_extracted" in kinds


# Sizes spoken as words are ambiguous for the SLM ("năm tám" = 58 or 5 and 8); the rules read
# them with the app's number reader, and the SLM now gets the same reading. Measured on 38
# held-out gipformer transcripts (2026-11-19): rules + SLM 10 -> 12 of 38 cases without a
# critical error, with the stricter nodule matching of slm_merge.
def test_the_slm_reads_spoken_numbers_as_digits(api, fake) -> None:
    rid = new_case(api)
    for line in ("thùy phải kích thước mười một nhân mười bảy nhân năm tám", "TI-RADS bốn"):
        api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": line})
    view = wait_slm(api, rid)
    assert fake.calls[-1][-1]["content"].endswith(
        "thùy phải kích thước 11 nhân 17 nhân 58\ntirads 4"
    )
    # the answer stays tied to the transcript as dictated: it is used, not queued again
    assert view["slm"]["state"] == "ready"
    assert view["transcript"][0]["text"].startswith("thùy phải kích thước mười một")


def test_slm_reads_the_dictation_once_when_it_ends(store, fake) -> None:
    engines = AsrEngineManager(
        [EngineSlot(EngineMode.FAST, "Fake", "fake", "CPU", lambda: FakeAsrEngine(ASR_LINE))],
        EngineMode.FAST,
    )
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        ui_dir="__none__",
        slm_backend="off",
        slm_debounce_s=0,
    )
    app = create_app(settings=settings, store=store, engines=engines, slm_client=fake)
    with TestClient(app) as c:
        rid = new_case(c)
        with c.websocket_connect(f"/api/v1/reports/{rid}/dictation") as ws:
            assert ws.receive_json()["state"] == "listening"
            for _ in range(2):
                ws.send_bytes(utterance(1.2))
                ws.send_text('{"type": "pause"}')
                while ws.receive_json().get("state") != "paused":
                    pass
                ws.send_text('{"type": "resume"}')
                assert ws.receive_json()["state"] == "listening"
            time.sleep(0.1)
            view = c.get(f"/api/v1/reports/{rid}").json()
            assert len(view["transcript"]) == 2
            # nothing is read while the physician is still dictating
            assert view["slm"]["state"] == "queued"
            assert fake.calls == []
            ws.send_text('{"type": "stop"}')
            while ws.receive_json().get("state") != "stopped":
                pass
        view = wait_slm(c, rid)
    assert view["slm"]["state"] == "ready"
    assert len(fake.calls) == 1
    assert fake.calls[0][-1]["content"].endswith(f"{ASR_LINE_READ}\n{ASR_LINE_READ}")


def test_physician_choice_beats_the_slm(api) -> None:
    rid = new_case(api)
    api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
    api.put(f"/api/v1/reports/{rid}/overrides/nodules.1.margin", json={"value": "irregular"})
    view = wait_slm(api, rid)
    assert view["fields"]["nodules.1.margin"]["value"] == "irregular"
    assert view["fields"]["nodules.1.margin"]["status"] == "confirmed"


def test_answer_for_an_old_transcript_is_not_used(store, fake) -> None:
    # rules + SLM mode; as sole source the last answer stays until the next (test below)
    for api in make_client(store, fake, sole=False):
        _old_answer_is_not_used(api)


def _old_answer_is_not_used(api) -> None:
    rid = new_case(api)
    api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
    wait_slm(api, rid)
    view = api.post(
        f"/api/v1/reports/{rid}/transcript-segments", json={"text": "hạch cổ phải bình thường"}
    ).json()
    assert view["slm"]["state"] in ("queued", "running")
    assert view["fields"]["nodules.1.echogenic_foci"]["value"] is None
    assert wait_slm(api, rid)["fields"]["nodules.1.echogenic_foci"]["value"] == [
        "macrocalcifications"
    ]


class GatedSlmClient(FakeSlmClient):
    """Answers only once the test opens the gate, so the case can be finalized first."""

    def __init__(self, response: str) -> None:
        super().__init__(response)
        self.gate = threading.Event()

    async def complete_json(self, messages, schema, options) -> str:
        while not self.gate.is_set():
            await asyncio.sleep(0.01)
        return await super().complete_json(messages, schema, options)


@pytest.fixture
def gated() -> GatedSlmClient:
    return GatedSlmClient(SLM_ANSWER)


@pytest.fixture
def gated_api(store, gated) -> Iterator[TestClient]:
    # built during setup so the app's logging setup runs before caplog attaches its handler
    yield from make_client(store, gated)


def test_answer_arriving_after_finalization_is_recorded_not_used(
    gated_api, gated, store, caplog
) -> None:
    # 2026-12-02 manual test: 12 of 16 cases were finalized 1-9 s before the SLM answered and the
    # answer vanished without a trace. The signed report must stay as signed, and the case history
    # must say that the AI answered too late.
    c = gated_api
    with caplog.at_level("INFO", logger="app"):
        rid = new_case(c)
        view = c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
        assert view.json()["slm"]["state"] in ("queued", "running")
        assert c.post(f"/api/v1/reports/{rid}/finalization").json()["status"] == "finalized"
        signed = c.get(f"/api/v1/reports/{rid}").json()
        gated.gate.set()
        for _ in range(200):
            events = c.get(f"/api/v1/reports/{rid}/events").json()
            if any(e["kind"] == "slm_discarded" for e in events):
                break
            time.sleep(0.02)
        after = c.get(f"/api/v1/reports/{rid}").json()
    late = [e for e in events if e["kind"] == "slm_discarded"]
    assert len(late) == 1, [e["kind"] for e in events]
    assert "hoàn tất" in late[0]["summary"]
    assert after["fields"] == signed["fields"]
    assert after["nodules"] == signed["nodules"]
    assert store.get_report(rid).state.slm is None
    assert any("after finalization" in r.getMessage() for r in caplog.records)


def test_slm_failure_leaves_the_rules_working(store) -> None:
    for c in make_client(store, FakeSlmClient(error=SlmUnavailableError("down"))):
        rid = new_case(c)
        c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
        view = wait_slm(c, rid)
        assert view["slm"]["state"] == "error"
        assert view["slm"]["error_code"] == "SLM_UNAVAILABLE"
        assert view["fields"]["nodules.1.composition"]["value"] == "solid"


def test_invalid_answer_is_retried_once_then_reported(store) -> None:
    slm_client = FakeSlmClient("{not json")
    for c in make_client(store, slm_client):
        rid = new_case(c)
        c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
        assert wait_slm(c, rid)["slm"]["error_code"] == "SLM_INVALID_OUTPUT"
    assert len(slm_client.calls) == 2


SENTINEL = "SENTINEL-PHI-123"  # stands for dictated text the SLM copied into a field


@pytest.fixture
def leaky_api(store) -> Iterator[TestClient]:
    # built during setup so the app's logging setup runs before caplog attaches its handler
    size = {"length_mm": SENTINEL, f"{SENTINEL}-key": 1}  # a bad value and an unknown key
    answer = json.dumps({"nodules": [{"nodule_id": 1, "size": size}]})
    yield from make_client(store, FakeSlmClient(answer))


def test_invalid_answer_never_stores_or_logs_what_the_slm_wrote(leaky_api, store, caplog) -> None:
    with caplog.at_level("DEBUG", logger="app"):
        rid = new_case(leaky_api)
        leaky_api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
        view = wait_slm(leaky_api, rid)
        events = leaky_api.get(f"/api/v1/reports/{rid}/events").json()
    assert view["slm"]["error_code"] == "SLM_INVALID_OUTPUT"
    record = store.get_report(rid).state.slm
    assert record.error_message is not None
    assert "nodules.0.size.length_mm" in record.error_message  # still says where it went wrong
    with store.engine.connect() as conn:
        payloads = conn.execute(select(report_events.c.payload)).scalars().all()
    assert {"request_version": record.request_version, "error": record.error_message} in payloads
    assert caplog.records, "the invalid answer should still be logged"
    for text in (
        caplog.text,
        *(r.getMessage() for r in caplog.records),
        store.get_report(rid).state.model_dump_json(),
        json.dumps(payloads),
        json.dumps(view),
        json.dumps(events),
    ):
        assert SENTINEL not in text


def test_slm_is_off_by_default(client) -> None:
    rid = new_case(client)
    view = client.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE}).json()
    assert view["slm"]["state"] == "off"


# -- Ollama adapter -------------------------------------------------------------------------
def ollama(handler) -> OllamaClient:
    return OllamaClient("http://ollama", "qwen3.5:4b", 5, transport=httpx.MockTransport(handler))


@pytest.mark.anyio
async def test_ollama_request_matches_the_benchmark() -> None:
    seen: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        if "think" in body:  # first try: model without a thinking switch
            return httpx.Response(400, text='"think" is not supported')
        return httpx.Response(200, json={"message": {"content": SLM_ANSWER}})

    req = extraction_request(get_ontology())
    out = await ollama(handler).complete_json(req.messages("x"), req.schema, req.options)
    assert out == SLM_ANSWER
    assert seen[0]["think"] is False and "think" not in seen[1]
    assert seen[0]["format"] == req.schema and seen[0]["options"] == req.options
    assert seen[0]["model"] == "qwen3.5:4b" and seen[0]["stream"] is False


@pytest.mark.anyio
async def test_ollama_errors_are_typed() -> None:
    missing = ollama(lambda r: httpx.Response(404, json={"error": "model not found"}))
    with pytest.raises(SlmModelMissingError):
        await missing.complete_json([], {}, {})

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(SlmUnavailableError):
        await ollama(refuse).complete_json([], {}, {})


@pytest.mark.anyio
async def test_ollama_error_body_is_not_kept() -> None:
    """The error body can echo the request (the transcript); only the status is kept."""
    echo = ollama(lambda r: httpx.Response(500, json={"error": f"bad input near {SENTINEL}"}))
    with pytest.raises(SlmUnavailableError) as caught:
        await echo.complete_json([{"role": "user", "content": SENTINEL}], {}, {})
    assert "500" in caught.value.message
    assert SENTINEL not in caught.value.message and SENTINEL not in str(caught.value)


# -- the app sends exactly what the benchmark measured ---------------------------------------
BENCH = Path("eval/slm")


@pytest.mark.skipif(not (BENCH / "prompt.py").exists(), reason="SLM benchmark not present")
def test_app_request_is_the_benchmark_request() -> None:
    sys.path.insert(0, str(BENCH))
    import prompt as bench  # type: ignore[import-not-found]

    req = extraction_request(get_ontology())
    assert req.version == bench.PROMPT_VERSION
    assert list(req.few_shot) == bench.FEW_SHOT
    assert req.system == bench.SYSTEM and req.schema == bench.SCHEMA
    assert req.options == bench.OPTIONS


# ADR 0011 (cloud pipeline): the SLM answer alone fills the draft. Benchmark 2026-12-08: the
# SLM alone and rules + SLM differed by at most 0.7 points of edit rate, within the CIs.
def test_as_sole_source_the_draft_shows_only_the_slm_values(api, fake) -> None:
    rid = new_case(api)
    first = api.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE}).json()
    assert first["slm"]["state"] in ("queued", "running")
    assert first["fields"]["nodules.1.composition"]["value"] is None  # the rules wait
    assert first["nodules"], "the rules' nodule stays while the SLM runs"
    view = wait_slm(api, rid)
    assert view["fields"]["nodules.1.composition"]["value"] is None  # the SLM did not say it
    margin = view["fields"]["nodules.1.margin"]
    assert margin["value"] == "smooth"
    assert view["fields"]["nodules.1.echogenic_foci"]["value"] == ["macrocalcifications"]
    assert view["nodules"][0]["assessment"]["tr_status"] == "provisional"


def test_as_sole_source_a_failed_slm_falls_back_to_the_rules(store) -> None:
    for c in make_client(store, FakeSlmClient(error=SlmUnavailableError("down")), sole=True):
        rid = new_case(c)
        c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
        view = wait_slm(c, rid)
        assert view["slm"]["state"] == "error"
        assert view["fields"]["nodules.1.composition"]["value"] == "solid"


def test_as_sole_source_without_an_slm_the_rules_fill_the_draft(store) -> None:
    for c in make_client(store, None, sole=True):
        rid = new_case(c)
        view = c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE}).json()
        assert view["slm"]["state"] == "off"
        assert view["fields"]["nodules.1.composition"]["value"] == "solid"


# Seen in the app, 2026-12-09: re-reading the gland emptied the nodule tabs until the new answer
# came. The last answer stays on screen while the next one is read.
def test_as_sole_source_the_last_answer_stays_while_the_next_is_read(gated_api, gated) -> None:
    c = gated_api
    rid = new_case(c)
    c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": ASR_LINE})
    gated.gate.set()
    first = wait_slm(c, rid)
    assert first["fields"]["nodules.1.margin"]["value"] == "smooth"
    gated.gate.clear()
    again = c.post(
        f"/api/v1/reports/{rid}/transcript-segments", json={"text": "thùy phải 18 16 45"}
    ).json()
    assert again["slm"]["state"] in ("queued", "running")
    assert again["fields"]["nodules.1.margin"]["value"] == "smooth"
    assert [n["anchor"] for n in again["nodules"]] == [n["anchor"] for n in first["nodules"]]
    gated.gate.set()
    assert wait_slm(c, rid)["fields"]["nodules.1.margin"]["value"] == "smooth"


# Handover, 2026-12-24: "Không có vi vôi hóa" came back as micro-calcification and showed TR5
# for a TR4 nodule. Owner, 2026-12-26: the field is left empty and a reminder stays.
def test_a_denied_finding_is_left_empty_with_a_reminder(store) -> None:
    answer = json.loads(SLM_ANSWER)
    answer["nodules"][0]["echogenic_foci"]["value"] = ["punctate_echogenic_foci"]
    path = "nodules.1.echogenic_foci"
    line = "thùy phải 1/3 giữa có nhân đặc giảm âm không có vi vôi hóa kích thước 12 nhân 11 nhân 9"
    for c in make_client(store, FakeSlmClient(json.dumps(answer))):
        rid = new_case(c)
        c.post(f"/api/v1/reports/{rid}/transcript-segments", json={"text": line})
        view = wait_slm(c, rid)
        assert view["fields"][path]["value"] is None
        assert view["fields"][path]["status"] == "missing"
        about = [i for i in view["issues"] if i["field"] == path]
        assert [i["code"] for i in about] == ["DENIED_FINDING"]  # not "chưa mô tả" as well
        assert "không có vi vôi hóa" in about[0]["message"]
        # the physician's own value ends the reminder
        r = c.put(f"/api/v1/reports/{rid}/overrides/{path}", json={"value": ["none"]})
        assert r.status_code == 200
        assert "DENIED_FINDING" not in [i["code"] for i in r.json()["issues"]]
