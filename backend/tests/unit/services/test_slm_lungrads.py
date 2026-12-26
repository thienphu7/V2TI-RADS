"""The LLM reads Lung-RADS dictation with the same model and runner, its own request (ADR 0013)."""

import json
import time
from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.adapters.slm.fake import FakeSlmClient
from app.adapters.slm.openai_compat import chat_body
from app.core.config import Settings
from app.core.errors import SlmUnavailableError
from app.main import create_app
from app.services.seed import PATIENTS
from tests.helpers import sign
from tests.unit.services.test_slm import ASR_LINE, SLM_ANSWER, GatedSlmClient

API = "/api/v1/reports"
LINES = (
    "không có phim cũ để so sánh",
    "thùy trên phổi phải có một nốt đặc bờ đều kích thước chín nhân bảy mi li mét",
)
ANSWER = json.dumps(
    {
        "schema_version": "0.1",
        "fields": {
            "exam.comparison": {"value": "none", "quote": "không có phim cũ"},
            "lungs.nodule_count": {"value": "single", "quote": "một nốt"},
        },
        "nodules": [
            {
                "quote": "thùy trên phổi phải có một nốt đặc",
                "fields": {
                    "lobe": {"value": "right_upper", "quote": "thùy trên phổi phải"},
                    "attenuation": {"value": "solid", "quote": "nốt đặc"},
                    "size": {"value": {"long_mm": 9, "short_mm": 7}, "quote": "9 nhân 7"},
                    "evolution": {"value": "baseline", "quote": "không có phim cũ"},
                },
            }
        ],
    },
    ensure_ascii=False,
)


def make_client(store, slm_client, forms: str = "tirads-acr-2017,lungrads-2022"):
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        slm_debounce_s=0,
        forms=forms,
    )
    with TestClient(create_app(settings=settings, store=store, slm_client=slm_client)) as c:
        yield c


@pytest.fixture
def fake() -> FakeSlmClient:
    return FakeSlmClient(ANSWER)


@pytest.fixture
def api(store, fake) -> Iterator[TestClient]:
    yield from make_client(store, fake)


def new_case(c: TestClient) -> str:
    body = {
        "patient_id": PATIENTS[0].id,
        "template_id": "lungrads-nodule",
        "form_id": "lungrads-2022",
    }
    return c.post(API, json=body).json()["id"]


def dictate(c: TestClient, rid: str, *lines: str) -> dict:
    view = {}
    for line in lines:
        view = c.post(f"{API}/{rid}/transcript-segments", json={"text": line}).json()
    return view


def wait_slm(c: TestClient, rid: str) -> dict:
    for _ in range(200):
        view = c.get(f"{API}/{rid}").json()
        if view["slm"]["state"] in ("ready", "error"):
            return view
        time.sleep(0.02)
    raise AssertionError(f"SLM never finished: {view['slm']}")


def test_the_llm_fills_a_lung_case_and_the_engine_scores_it(api, fake) -> None:
    rid = new_case(api)
    first = dictate(api, rid, *LINES)
    assert first["slm"]["state"] in ("queued", "running")
    assert first["nodules"] == []  # no rule ever reads this transcript
    view = wait_slm(api, rid)
    assert view["slm"]["state"] == "ready" and view["slm"]["filled"] == 6
    assert view["slm"]["request_version"].startswith("lungrads-2022-")
    size = view["fields"]["nodules.1.size"]
    assert size["status"] == "suggested" and size["value"] == {"long_mm": 9, "short_mm": 7}
    assert (size["evidence"]["source"], size["evidence"]["quote"]) == ("slm", "9 nhân 7")
    assert size["evidence"]["segment_id"] == view["transcript"][1]["id"]
    assert view["nodules"][0]["anchor"] == f"seg:{view['transcript'][1]['id']}"
    assert view["lungrads"]["category"] == "4A" and view["lungrads"]["complete"] is True
    # its own prompt and schema; the model reads the numbers as digits
    system, *_, user = fake.calls[-1]
    assert "Lung-RADS" in system["content"] and "- I01: " in system["content"]
    assert user["content"].endswith("kích thước 9 nhân 7 mi li mét")


def test_a_physician_value_on_an_llm_nodule_stays_with_it(api) -> None:
    rid = new_case(api)
    dictate(api, rid, *LINES)
    nodule = wait_slm(api, rid)["nodules"][0]
    api.put(
        f"{API}/{rid}/overrides/nodules.{nodule['id']}.attenuation",
        json={"value": "part_solid", "nodule_anchor": nodule["anchor"]},
    )
    view = dictate(api, rid, "tim không to")  # a new line: the answer is read again
    assert view["slm"]["state"] in ("queued", "running")
    view = wait_slm(api, rid)
    assert view["fields"]["nodules.1.attenuation"]["value"] == "part_solid"
    assert view["fields"]["nodules.1.attenuation"]["status"] == "confirmed"


def test_an_answer_for_an_old_transcript_is_not_used(api) -> None:
    rid = new_case(api)
    dictate(api, rid, *LINES)
    wait_slm(api, rid)
    view = dictate(api, rid, "tim không to")
    assert view["slm"]["state"] in ("queued", "running")
    assert view["nodules"] == [] and view["fields"]["exam.comparison"]["value"] is None
    assert wait_slm(api, rid)["fields"]["exam.comparison"]["value"] == "none"


def test_a_failed_llm_leaves_the_case_to_the_physician(store) -> None:
    for c in make_client(store, FakeSlmClient(error=SlmUnavailableError("down"))):
        rid = new_case(c)
        dictate(c, rid, *LINES)
        view = wait_slm(c, rid)
        assert view["slm"]["state"] == "error"
        assert view["slm"]["error_code"] == "SLM_UNAVAILABLE"
        assert view["nodules"] == []
        assert all(f["value"] is None for f in view["fields"].values())


def test_an_answer_of_the_tirads_shape_is_invalid_for_a_lung_case(store) -> None:
    for c in make_client(store, FakeSlmClient(SLM_ANSWER)):
        rid = new_case(c)
        dictate(c, rid, *LINES)
        view = wait_slm(c, rid)
        assert view["slm"]["error_code"] == "SLM_INVALID_OUTPUT"


def test_without_the_llm_a_lung_case_is_filled_by_hand(store) -> None:
    for c in make_client(store, None):
        rid = new_case(c)
        view = dictate(c, rid, *LINES)
        assert view["slm"]["state"] == "off"
        assert view["nodules"] == []


def test_an_answer_after_finalization_is_recorded_not_used(store) -> None:
    gated = GatedSlmClient(ANSWER)
    for c in make_client(store, gated):
        rid = new_case(c)
        dictate(c, rid, *LINES)
        assert sign(c, rid).json()["status"] == "finalized"
        signed = c.get(f"{API}/{rid}").json()
        gated.gate.set()
        for _ in range(200):
            events = c.get(f"{API}/{rid}/events").json()
            if any(e["kind"] == "slm_discarded" for e in events):
                break
            time.sleep(0.02)
        after = c.get(f"{API}/{rid}").json()
        assert [e["kind"] for e in events].count("slm_discarded") == 1
        assert after["fields"] == signed["fields"] and after["lungrads"] == signed["lungrads"]
        assert store.get_report(rid).state.slm is None


def test_tirads_cases_keep_their_request_when_lung_is_enabled(api, fake) -> None:
    fake.response = SLM_ANSWER
    rid = api.post(API, json={"patient_id": PATIENTS[0].id, "template_id": "nodule"}).json()["id"]
    api.post(f"{API}/{rid}/transcript-segments", json={"text": ASR_LINE})
    view = wait_slm(api, rid)
    assert view["slm"]["state"] == "ready"
    assert view["slm"]["request_version"].startswith("onto")
    assert "lungrads" not in view["nodules"][0]
    assert "lungrads_extraction" not in store_record(api, rid)


def store_record(c: TestClient, rid: str) -> dict:
    state = c.app.state.store.get_report(rid).state  # type: ignore[attr-defined]
    return json.loads(state.slm.model_dump_json())


def test_the_openai_schema_name_follows_the_schema_id() -> None:
    lung = {"$id": "voice2rads/lungrads_extraction/0.1"}
    tirads = {"$id": "voice2rads/tirads_extraction/1.2"}
    name = lambda s: chat_body("m", [], s, {})["response_format"]["json_schema"]["name"]  # noqa: E731
    assert (name(lung), name(tirads), name({})) == (
        "lungrads_extraction",
        "tirads_extraction",
        "tirads_extraction",
    )


def test_a_normal_case_moves_to_the_nodule_template_when_the_llm_reads_a_nodule(api) -> None:
    body = {
        "patient_id": PATIENTS[0].id,
        "template_id": "lungrads-normal",
        "form_id": "lungrads-2022",
    }
    rid = api.post(API, json=body).json()["id"]
    dictate(api, rid, *LINES)
    view = wait_slm(api, rid)
    assert view["template_id"] == "lungrads-nodule"
    assert view["template_switch"]["from_template_id"] == "lungrads-normal"
    kinds = [e["kind"] for e in api.get(f"{API}/{rid}/events").json()]
    assert kinds.index("template_switched") > kinds.index("slm_extracted")
    text = "".join(
        sp["text"] for s in view["report"]["sections"] for ln in s["lines"] for sp in ln["spans"]
    )
    assert "kích thước ~ 9 x 7 mm (đường kính trung bình ~ 8 mm)" in text


def test_a_vertebra_or_a_tumour_stage_reaches_the_model_as_said(api, fake) -> None:
    rid = new_case(api)
    dictate(api, rid, "gai xương thân đốt sống T4", "u giai đoạn T2 N0 M0")
    wait_slm(api, rid)
    text = fake.calls[-1][-1]["content"]
    assert "đốt sống t4" in text and "giai đoạn t2 n0 m0" in text and "tirads" not in text


def test_a_thyroid_case_still_reads_the_shorthand_as_a_level(store) -> None:
    fake = FakeSlmClient(SLM_ANSWER)
    for c in make_client(store, fake):
        body = {"patient_id": PATIENTS[0].id, "template_id": "nodule"}
        rid = c.post(API, json=body).json()["id"]
        dictate(c, rid, "thùy phải có nhân đặc xếp loại T4")
        wait_slm(c, rid)
    assert fake.calls[-1][-1]["content"].endswith("xếp loại tirads 4")


# Owner, 2026-12-26: a denied finding is left empty with a reminder, not kept for "Hoàn tất".
def test_a_denied_finding_is_left_empty_with_a_reminder(store) -> None:
    answer = json.loads(ANSWER)
    path, quote = "lungs.other_findings", "không giãn phế nang, không xơ hóa"
    answer["fields"][path] = {"value": ["emphysema", "fibrosis"], "quote": quote}
    for c in make_client(store, FakeSlmClient(json.dumps(answer))):
        rid = new_case(c)
        dictate(c, rid, *LINES, quote)
        view = wait_slm(c, rid)
        assert view["fields"][path]["value"] is None
        codes = [i["code"] for i in view["issues"] if i["field"] == path]
        assert codes == ["LUNGRADS_NEGATED_QUOTE"]
        assert "giãn phế nang" not in json.dumps(view["report"], ensure_ascii=False).lower()
