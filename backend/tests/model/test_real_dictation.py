"""End-to-end dictation with the real local engines (excluded from CI).

Needs the models configured in .env and a recording:
  V2T_TEST_AUDIO=D:/VinAI/Vinmec/dataset/audio/SYN-003.m4a uv run pytest -m model -s
"""

import os
import time

import pytest
from fastapi.testclient import TestClient

from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.core.config import Settings
from app.main import create_app
from app.services.seed import PATIENTS

AUDIO = os.environ.get("V2T_TEST_AUDIO", "")
pytestmark = [
    pytest.mark.model,
    pytest.mark.skipif(not AUDIO or not os.path.exists(AUDIO), reason="set V2T_TEST_AUDIO"),
]


def load_pcm16(path: str) -> bytes:
    import numpy as np
    from faster_whisper import decode_audio

    audio = decode_audio(path, sampling_rate=16000)
    return (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()


@pytest.mark.parametrize("mode", ["fast", "accurate"])
def test_recording_streams_into_a_report(mode: str) -> None:
    store = SqlStore.from_url("sqlite://")
    migrations.upgrade(store.engine)
    for p in PATIENTS:
        store.save_patient(p)
    app = create_app(
        settings=Settings(auth_required=False, seed_demo=False, asr_preload=False), store=store
    )
    pcm = load_pcm16(AUDIO) + b"\x00\x00" * 16000
    with TestClient(app) as client:
        client.put("/api/v1/asr/active-engine", json={"mode": mode})
        for _ in range(120):
            engine = next(e for e in client.get("/api/v1/asr/engines").json()["engines"]
                          if e["mode"] == mode)  # fmt: skip
            if engine["state"] in ("ready", "error", "unavailable"):
                break
            time.sleep(0.5)
        assert engine["state"] == "ready", engine
        rid = client.post("/api/v1/reports", json={"patient_id": "p-demo-01"}).json()["id"]
        started = time.perf_counter()
        with client.websocket_connect(f"/api/v1/reports/{rid}/dictation") as ws:
            assert ws.receive_json()["state"] == "listening"
            chunk = 3200  # 100 ms
            for i in range(0, len(pcm), chunk):
                ws.send_bytes(pcm[i : i + chunk])
            ws.send_text('{"type": "stop"}')
            finals, partials, report = [], 0, None
            while True:
                msg = ws.receive_json()
                if msg["type"] == "final":
                    finals.append(msg["segment"]["text"])
                elif msg["type"] == "partial":
                    partials += 1
                elif msg["type"] == "report":
                    report = msg["report"]
                elif msg["type"] == "error":
                    pytest.fail(msg["message"])
                elif msg["type"] == "state" and msg["state"] == "stopped":
                    break
        elapsed = time.perf_counter() - started
    print(f"\n[{mode}] {len(finals)} segments, {partials} partials, {elapsed:.1f}s for "
          f"{len(pcm) / 32000:.1f}s audio")  # fmt: skip
    for text in finals:
        print("  >", text)
    assert finals and report is not None
    nodules = report["nodules"]
    print("  nodules:", [(n["index"], n["assessment"]["tr_level"]) for n in nodules])
    assert report["transcript"][0]["engine"] in ("zipformer-30m-rnnt", "phowhisper-large")
