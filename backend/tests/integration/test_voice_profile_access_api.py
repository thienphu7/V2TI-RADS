"""A voice profile belongs to one account and needs that physician's consent (ADR 0009)."""

from fastapi.testclient import TestClient

from tests.conftest import TEST_USER, decide_voice_consent
from tests.helpers import API

OTHER = {"username": "bs.khac", "full_name": "Bác sĩ Khác", "password": "mat-khau-khac-1"}
VARIANT = {"field_key": "nodule.lobe", "value": "left", "heard": "từ trái"}


def _grant(client: TestClient) -> None:
    r = decide_voice_consent(client, voice_profile="granted", voice_model_training="declined")
    assert r.status_code == 200, r.text


def _profile(client: TestClient) -> str:
    r = client.post(f"{API}/voice-profiles", json={"name": "Giọng của tôi"})
    assert r.status_code == 201, r.text
    assert (
        client.post(f"{API}/voice-profiles/{r.json()['id']}/variants", json=VARIANT).status_code
        == 201
    )
    return r.json()["id"]


def _report(client: TestClient) -> str:
    r = client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    return r.json()["id"]


def _say(client: TestClient, rid: str, profile_id: str):
    body = {"text": "từ trái có nhân đặc giảm âm", "profile_id": profile_id}
    return client.post(f"{API}/reports/{rid}/transcript-segments", json=body)


def _switch_to_other_user(client: TestClient) -> None:
    client.cookies.clear()
    assert client.post(f"{API}/auth/users", json=OTHER).status_code == 201
    _grant(client)


def test_profile_needs_consent_to_the_voice_profile_purpose(client: TestClient) -> None:
    undecided = client.post(f"{API}/voice-profiles", json={"name": "Giọng của tôi"})
    assert (undecided.status_code, undecided.json()["error"]["code"]) == (
        403,
        "VOICE_CONSENT_REQUIRED",
    )
    assert undecided.json()["error"]["details"] == {"purpose": "voice_profile"}
    # agreeing to the other purpose is not agreeing to this one
    decide_voice_consent(client, voice_profile="declined", voice_model_training="granted")
    assert client.post(f"{API}/voice-profiles", json={"name": "x"}).status_code == 403
    _grant(client)
    assert client.post(f"{API}/voice-profiles", json={"name": "Giọng của tôi"}).status_code == 201


def test_profile_records_its_owner(client: TestClient) -> None:
    _grant(client)
    pid = _profile(client)
    me = client.get(f"{API}/auth/session").json()["user"]
    assert me["username"] == TEST_USER["username"]
    assert client.get(f"{API}/voice-profiles/{pid}").json()["user_id"] == me["id"]


def test_another_physician_cannot_see_change_or_use_the_profile(client: TestClient) -> None:
    _grant(client)
    pid = _profile(client)
    variant_id = client.get(f"{API}/voice-profiles/{pid}").json()["variants"][0]["id"]
    rid = _report(client)
    _switch_to_other_user(client)

    assert client.get(f"{API}/voice-profiles").json() == []
    for r in (
        client.get(f"{API}/voice-profiles/{pid}"),
        client.post(f"{API}/voice-profiles/{pid}/variants", json={**VARIANT, "heard": "tù trái"}),
        client.delete(f"{API}/voice-profiles/{pid}/variants/{variant_id}"),
        _say(client, rid, pid),
    ):
        assert (r.status_code, r.json()["error"]["code"]) == (404, "VOICE_PROFILE_NOT_FOUND")
    # nothing was stored, and the report is not read with the other physician's confusions
    view = client.get(f"{API}/reports/{rid}").json()
    assert view["transcript"] == [] and view["voice_profile"] is None
    with client.websocket_connect(f"{API}/reports/{rid}/dictation?profile_id={pid}") as ws:
        assert ws.receive_json()["code"] == "VOICE_PROFILE_NOT_FOUND"


def test_withdrawing_consent_stops_the_profile_but_lets_it_be_cleared(client: TestClient) -> None:
    _grant(client)
    pid = _profile(client)
    variant_id = client.get(f"{API}/voice-profiles/{pid}").json()["variants"][0]["id"]
    rid = _report(client)
    assert _say(client, rid, pid).json()["voice_profile"] == {"id": pid, "version": 2}

    decide_voice_consent(client, voice_profile="declined", voice_model_training="declined")
    refused = _say(client, rid, pid)
    assert (refused.status_code, refused.json()["error"]["code"]) == (403, "VOICE_CONSENT_REQUIRED")
    more = client.post(f"{API}/voice-profiles/{pid}/variants", json={**VARIANT, "heard": "tù trái"})
    assert more.status_code == 403
    with client.websocket_connect(f"{API}/reports/{rid}/dictation?profile_id={pid}") as ws:
        assert ws.receive_json()["code"] == "VOICE_CONSENT_REQUIRED"
    # the physician can still see what is kept and turn it off; dictation without a profile works
    assert client.get(f"{API}/voice-profiles/{pid}").status_code == 200
    assert (
        client.delete(f"{API}/voice-profiles/{pid}/variants/{variant_id}").json()["variants"] == []
    )
    plain = client.post(f"{API}/reports/{rid}/transcript-segments", json={"text": "bờ đều"})
    assert plain.status_code == 201
