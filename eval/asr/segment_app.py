"""Cut the benchmark recordings the way the app does (the app's own DictationSession).

The main benchmark cuts with Silero VAD into segments of up to 20 s. The app cuts at every
pause, so it decodes shorter pieces, often a single report line or half of one. Prompting and
hotwords may behave differently on those, so the biasing experiment runs on both cuts.

The app today cuts with Silero and a 1.0 s end silence (``--detector silero
--end-silence-ms 1000``, core/config.py); the defaults below (energy, 0.8 s) are kept so the
earlier reports reproduce. A recording that gives no utterance, or a failure inside the
session, stops the run instead of yielding an empty cut.

Two steps, because the recordings are .m4a (decoded in the benchmark venv) while the VAD lives
in the backend (project venv):

  <bench>/.venv/Scripts/python eval/asr/segment_app.py decode --audio-dir <dir> --out <raw dir>
  uv run python eval/asr/segment_app.py cut --raw-dir <raw dir> --manifest <work>/manifest.jsonl \
      --out <work-app>

``cut`` writes <work-app>/manifest.jsonl (same shape as prepare.py) and <work-app>/noise.jsonl:
stretches between the app's utterances (no speech by the VAD's measure: breathing, clicks,
room noise), plus synthetic silence and white noise, to check what a model writes when nobody
is speaking.
"""

import argparse
import array
import asyncio
import json
import random
import sys
import wave
import zlib
from pathlib import Path

SR = 16000


def decode(a: argparse.Namespace) -> None:
    import numpy as np
    from faster_whisper import decode_audio

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    for path in sorted(Path(a.audio_dir).glob("SYN-*.*")):
        audio = decode_audio(str(path), sampling_rate=SR)
        pcm = (np.clip(audio, -1, 1) * 32767).astype(np.int16).tobytes()
        _write(out / f"{path.stem}.wav", pcm)
        print(f"{path.stem}: {len(audio) / SR:.1f}s")


def _write(path: Path, pcm: bytes) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm)


def _read(path: Path) -> bytes:
    with wave.open(str(path), "rb") as w:
        assert w.getframerate() == SR and w.getsampwidth() == 2 and w.getnchannels() == 1
        return w.readframes(w.getnframes())


async def _utterances(
    pcm: bytes, end_silence_ms: int, detector: str = "energy", gate: bool = False
) -> list[tuple[float, float, float, bytes]]:
    """(start s, end s, close s, audio) of every final the app would decode.

    close is when the session handed the utterance to the decoder (stream time).
    """
    from datetime import UTC, datetime

    from app.adapters.asr.speech_gate import SileroSpeechGate, SileroStream
    from app.services.dictation import DictationSession, VadConfig

    t0 = datetime(2026, 1, 1, tzinfo=UTC)
    store: dict[str, tuple[bytes, float]] = {}
    finals: list[tuple[float, float, float, bytes]] = []
    session: DictationSession

    closed_at: dict[int, float] = {}

    class Capture:
        # same signature as the app's engines: the session passes the previous line and the words
        async def transcribe(
            self, audio: bytes, sample_rate_hz: int, context: str = "", terms: object = None
        ) -> str:
            key = str(len(store))
            store[key] = (audio, 0.0)
            return key

    async def on_final(utt: int, key: str, started: datetime, ended: datetime) -> None:
        audio, _ = store[key]
        s, e = (started - t0).total_seconds(), (ended - t0).total_seconds()
        # an utterance cut for length is handed over at once; others when the pause is over
        finals.append((s, e, closed_at.get(utt, e), audio))

    async def ignore(*_args: object) -> None:
        return None

    errors: list[str] = []

    async def on_error(code: str, message: str) -> None:
        errors.append(f"{code}: {message}")

    engine = Capture()
    session = DictationSession(
        lambda: engine,
        on_partial=ignore,
        on_final=on_final,
        on_error=on_error,
        vad=VadConfig(end_silence_ms=end_silence_ms, detector=detector),
        has_speech=SileroSpeechGate().has_speech if gate else None,
        speech_prob=SileroStream() if detector == "silero" else None,
        clock=lambda: t0,
    )
    # the stream runs faster than real time here, so record the stream time at which each
    # utterance is closed (handed to the decoder) inside the session itself
    close = session._close_utterance

    def timed_close() -> None:
        if session._utt is not None:
            closed_at.setdefault(session._utt_id, session._processed / (SR * 2))
        close()

    session._close_utterance = timed_close  # type: ignore[method-assign]
    step = SR * 2 // 50  # 20 ms steps
    for i in range(0, len(pcm), step):
        await session.feed(pcm[i : i + step])
        await asyncio.sleep(0)
    await session.close()
    if errors:
        # the session swallows decoding errors to keep live dictation going; a cut must not
        raise RuntimeError(f"the app's dictation session failed: {errors[0]}")
    return sorted(finals)


def add_noise(pcm: bytes, kind: str, seed: str) -> bytes:
    """Mix a room-noise condition into a clean recording.

    pink:   steady pink noise (fan, air conditioning) at 15 dB below the speech level.
    bursts: short broadband bursts (keyboard, mouse, probe clicks, a door) of 60-400 ms every
            2-6 s at the speech level, over faint pink noise at 30 dB below it.
    The speech level is the RMS of the loudest half of the 20 ms frames.
    """
    if kind == "none":
        return pcm
    import numpy as np

    x = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    frames = x[: len(x) // 320 * 320].reshape(-1, 320)
    rms = np.sqrt((frames**2).mean(axis=1))
    level = float(np.sqrt((np.sort(rms)[len(rms) // 2 :] ** 2).mean()))
    rng = np.random.default_rng(zlib.crc32(seed.encode()))
    white = rng.standard_normal(len(x))
    spectrum = np.fft.rfft(white) / np.sqrt(np.arange(1, len(white) // 2 + 2))
    pink = np.fft.irfft(spectrum, n=len(x))
    pink /= pink.std()
    if kind == "pink":
        noise = pink * level * 10 ** (-15 / 20)
    else:
        noise = pink * level * 10 ** (-30 / 20)
        t = rng.uniform(0.5, 3.0)
        while t < len(x) / SR:
            n = int(rng.uniform(0.06, 0.4) * SR)
            i = int(t * SR)
            burst = rng.standard_normal(min(n, len(x) - i)) * np.exp(
                -np.arange(min(n, len(x) - i)) / (0.3 * n)
            )
            noise[i : i + len(burst)] += burst * level
            t += rng.uniform(2.0, 6.0)
    y = np.clip(x + noise, -1, 1)
    return (y * 32767).astype(np.int16).tobytes()


def cut(a: argparse.Namespace) -> None:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))
    raw, out = Path(a.raw_dir), Path(a.out)
    (out / "segments").mkdir(parents=True, exist_ok=True)
    (out / "noise").mkdir(exist_ok=True)
    with open(a.manifest, encoding="utf-8") as f:
        bench = {j["id"]: j for j in map(json.loads, f)}
    rows, noise = [], []
    for cid, rec in bench.items():
        pcm = add_noise(_read(raw / f"{cid}.wav"), a.noise, seed=cid)
        utts = asyncio.run(_utterances(pcm, a.end_silence_ms, a.detector, a.gate))
        if not utts:
            raise SystemExit(
                f"{cid}: the app's VAD cut no utterance (detector {a.detector}, end silence "
                f"{a.end_silence_ms} ms); check the recording before scoring anything"
            )
        segs = []
        for k, (s, e, closed, audio) in enumerate(utts):
            p = out / "segments" / f"{cid}_{k:03d}.wav"
            _write(p, audio)
            segs.append({"path": str(p), "start": round(s, 3), "end": round(e, 3),
                         "closed": round(closed, 3)})  # fmt: skip
        # gaps of at least 1.5 s between utterances: keep the middle, at most 3 s
        for k in range(1, len(utts)):
            gs, ge = utts[k - 1][1] + 0.3, utts[k][0] - 0.3
            if ge - gs < 1.5:
                continue
            mid = (gs + ge) / 2
            gs, ge = max(gs, mid - 1.5), min(ge, mid + 1.5)
            p = out / "noise" / f"{cid}_gap{k:03d}.wav"
            _write(p, pcm[int(gs * SR) * 2 : int(ge * SR) * 2])
            noise.append({"id": p.stem, "kind": "gap", "path": str(p), "duration": ge - gs})
        rows.append({**{k: rec[k] for k in ("id", "type", "duration", "reference")},
                     "segments": segs})  # fmt: skip
        print(f"{cid}: {len(segs)} utterances, median "
              f"{sorted(x['end'] - x['start'] for x in segs)[len(segs) // 2]:.1f}s")  # fmt: skip
    rng = random.Random(0)
    for name, level in (("silence", 0), ("white-50db", 0.0032), ("white-40db", 0.01)):
        for k in range(5):
            samples = array.array("h", (int(rng.gauss(0, level) * 32767) for _ in range(SR * 2)))
            p = out / "noise" / f"{name}_{k}.wav"
            _write(p, samples.tobytes())
            noise.append({"id": p.stem, "kind": name, "path": str(p), "duration": 2.0})
    with open(out / "manifest.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    with open(out / "noise.jsonl", "w", encoding="utf-8") as f:
        for r in noise:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    n = sum(len(r["segments"]) for r in rows)
    print(f"{n} utterances, {len(noise)} noise clips -> {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("decode")
    d.add_argument("--audio-dir", required=True)
    d.add_argument("--out", required=True)
    c = sub.add_parser("cut")
    c.add_argument("--raw-dir", required=True)
    c.add_argument("--manifest", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--end-silence-ms", type=int, default=800)
    c.add_argument("--detector", choices=["energy", "silero"], default="energy")
    c.add_argument("--gate", action="store_true", help="Silero speech check before decoding")
    c.add_argument("--noise", choices=["none", "pink", "bursts"], default="none")
    a = ap.parse_args()
    decode(a) if a.cmd == "decode" else cut(a)


if __name__ == "__main__":
    main()
