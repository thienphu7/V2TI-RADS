"""Voice profiles over the API: variants are versioned and each report keeps the version it used."""

import array
import math

import pytest

from tests.conftest import decide_voice_consent

API = "/api/v1"
ACCENT = "từ trái có nhân đặc giảm âm"


@pytest.fixture(autouse=True)
def consenting_physician(client) -> None:
    # profiles need the signed-in physician's consent to the voice_profile purpose (ADR 0009)
    r = decide_voice_consent(client, voice_profile="granted", voice_model_training="declined")
    assert r.status_code == 200, r.text


def create_report(client) -> str:
    res = client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    assert res.status_code == 201
    return res.json()["id"]


def create_profile(client, name: str = "BS Demo") -> dict:
    res = client.post(f"{API}/voice-profiles", json={"name": name})
    assert res.status_code == 201, res.text
    return res.json()


def add_variant(client, pid: str, field_key: str, value: str, heard: str):
    return client.post(
        f"{API}/voice-profiles/{pid}/variants",
        json={"field_key": field_key, "value": value, "heard": heard},
    )


def say(client, rid: str, text: str, profile_id: str | None = None) -> dict:
    body = {"text": text} if profile_id is None else {"text": text, "profile_id": profile_id}
    res = client.post(f"{API}/reports/{rid}/transcript-segments", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def lobe(view: dict):
    field = view["fields"].get("nodules.1.lobe")
    return None if field is None else field["value"]


def test_profile_versions_grow_with_each_variant_change(client) -> None:
    profile = create_profile(client)
    assert (profile["version"], profile["variants"]) == (1, [])
    added = add_variant(client, profile["id"], "nodule.lobe", "left", "từ trái")
    assert added.status_code == 201, added.text
    v2 = added.json()
    assert v2["version"] == 2
    variant = v2["variants"][0]
    assert (variant["field_key"], variant["value"], variant["heard"]) == (
        "nodule.lobe",
        "left",
        "từ trái",
    )
    res = client.delete(f"{API}/voice-profiles/{profile['id']}/variants/{variant['id']}")
    assert res.status_code == 200
    assert (res.json()["version"], res.json()["variants"]) == (3, [])
    listed = client.get(f"{API}/voice-profiles").json()
    assert [(p["id"], p["version"]) for p in listed] == [(profile["id"], 3)]


def test_unsafe_variant_is_refused_with_its_reason(client) -> None:
    pid = create_profile(client)["id"]
    res = add_variant(client, pid, "nodule.lobe", "right", "thùy trái")
    assert res.status_code == 400
    assert res.json()["error"]["code"] == "VOICE_VARIANT_REJECTED"
    assert res.json()["error"]["details"]["reason"] == "standard_phrase"
    assert client.get(f"{API}/voice-profiles/{pid}").json()["version"] == 1


def test_unknown_profile_is_an_error_not_a_silent_fallback(client) -> None:
    rid = create_report(client)
    res = client.post(
        f"{API}/reports/{rid}/transcript-segments", json={"text": ACCENT, "profile_id": "nope"}
    )
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "VOICE_PROFILE_NOT_FOUND"
    assert client.get(f"{API}/reports/{rid}").json()["transcript"] == []


def test_dictation_without_a_profile_is_unchanged(client) -> None:
    pid = create_profile(client)["id"]
    add_variant(client, pid, "nodule.lobe", "left", "từ trái")
    view = say(client, create_report(client), ACCENT)
    assert view["voice_profile"] is None
    assert lobe(view) is None


def test_report_uses_the_profile_version_it_recorded(client) -> None:
    pid = create_profile(client)["id"]
    variant = add_variant(client, pid, "nodule.lobe", "left", "từ trái").json()["variants"][0]
    rid = create_report(client)
    view = say(client, rid, ACCENT, pid)
    assert view["voice_profile"] == {"id": pid, "version": 2}
    assert lobe(view) == "left"
    assert view["fields"]["nodules.1.lobe"]["evidence"]["fuzzy"] is True
    # the physician turns the variant off: the report keeps reading with version 2 ...
    client.delete(f"{API}/voice-profiles/{pid}/variants/{variant['id']}")
    view = client.get(f"{API}/reports/{rid}").json()
    assert (view["voice_profile"]["version"], lobe(view)) == (2, "left")
    # ... until dictation continues with the profile, which moves the draft to the new version
    view = say(client, rid, "bờ đều", pid)
    assert (view["voice_profile"]["version"], lobe(view)) == (3, None)


def test_finalized_report_does_not_change_when_the_profile_changes(client) -> None:
    pid = create_profile(client)["id"]
    variant = add_variant(client, pid, "nodule.lobe", "left", "từ trái").json()["variants"][0]
    rid = create_report(client)
    say(client, rid, ACCENT, pid)
    before = client.post(f"{API}/reports/{rid}/finalization")
    assert before.status_code == 200, before.text
    client.delete(f"{API}/voice-profiles/{pid}/variants/{variant['id']}")
    add_variant(client, pid, "nodule.lobe", "right", "từ trái chú")
    after = client.get(f"{API}/reports/{rid}").json()
    assert after["voice_profile"] == {"id": pid, "version": 2}
    assert lobe(after) == "left"
    assert after["report"] == before.json()["report"]


def test_edited_line_is_read_with_the_profile(client) -> None:
    pid = create_profile(client)["id"]
    add_variant(client, pid, "nodule.lobe", "left", "từ trái")
    rid = create_report(client)
    seg = say(client, rid, "thùy phải có nhân đặc giảm âm")["transcript"][0]
    res = client.patch(
        f"{API}/reports/{rid}/transcript-segments/{seg['id']}",
        json={"text": ACCENT, "profile_id": pid},
    )
    assert res.status_code == 200, res.text
    assert (res.json()["voice_profile"], lobe(res.json())) == ({"id": pid, "version": 2}, "left")


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_dictation_socket_records_the_profile(client) -> None:
    pid = create_profile(client)["id"]
    rid = create_report(client)
    with client.websocket_connect(f"{API}/reports/{rid}/dictation?profile_id=nope") as ws:
        msg = ws.receive_json()
        assert (msg["type"], msg["code"]) == ("error", "VOICE_PROFILE_NOT_FOUND")
    with client.websocket_connect(f"{API}/reports/{rid}/dictation?profile_id={pid}") as ws:
        assert ws.receive_json()["state"] == "listening"
        silence = b"\x00\x00" * 8000
        ws.send_bytes(silence + _tone(1.2) + silence * 3)
        ws.send_text('{"type": "stop"}')
        reports = []
        while True:
            msg = ws.receive_json()
            if msg["type"] == "report":
                reports.append(msg["report"])
            if msg["type"] == "state" and msg["state"] == "stopped":
                break
    assert reports and reports[-1]["voice_profile"] == {"id": pid, "version": 1}


def _tone(seconds: float) -> bytes:
    return array.array(
        "h",
        (int(6000 * math.sin(2 * math.pi * 220 * i / 16000)) for i in range(int(16000 * seconds))),
    ).tobytes()
