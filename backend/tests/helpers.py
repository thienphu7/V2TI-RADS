"""Small helpers shared by the API tests: synthetic audio and the steps a physician takes."""

import array
import math

API = "/api/v1"
_SILENCE = b"\x00\x00" * 8000  # 0.5 s of 16 kHz PCM16


def tone(seconds: float) -> bytes:
    """A 220 Hz tone as 16 kHz mono PCM16: synthetic 'speech' for the VAD, never a real voice."""
    return array.array(
        "h",
        (int(6000 * math.sin(2 * math.pi * 220 * i / 16000)) for i in range(int(16000 * seconds))),
    ).tobytes()


def utterance(seconds: float) -> bytes:
    """One utterance as the microphone sends it: a short pause, the tone, then a long pause."""
    return _SILENCE + tone(seconds) + _SILENCE * 3


def create_report(client, template_id: str = "nodule") -> str:
    res = client.post(
        f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": template_id}
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def say(client, rid: str, text: str, profile_id: str | None = None) -> dict:
    """A typed line, with this browser's voice profile when given."""
    body = {"text": text} if profile_id is None else {"text": text, "profile_id": profile_id}
    res = client.post(f"{API}/reports/{rid}/transcript-segments", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def first_lobe(view: dict):
    field = view["fields"].get("nodules.1.lobe")
    return None if field is None else field["value"]


def seen(view: dict) -> dict[str, str]:
    """The header that says a change is made on this version of the case."""
    return {"If-Match": f'"{view["version"]}"'}


def sign(client, rid: str):
    """Hoàn tất on the case as it is now."""
    view = client.get(f"{API}/reports/{rid}").json()
    return client.post(f"{API}/reports/{rid}/finalization", headers=seen(view))
