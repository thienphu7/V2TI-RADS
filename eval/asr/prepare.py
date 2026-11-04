"""Cut every recording into VAD segments shared by all models.

Usage:
  python eval/asr/prepare.py --audio-dir <dir of SYN-xxx.m4a> --data <synthetic_all.jsonl> \
      --work-dir <output dir>

Writes <work-dir>/segments/<id>_<k>.wav (16 kHz mono) and <work-dir>/manifest.jsonl with
one line per recording: id, type, duration, segment list and the reference script.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import soundfile as sf
from faster_whisper import decode_audio
from faster_whisper.vad import VadOptions, get_speech_timestamps

SR = 16000
MAX_SEGMENT_S = 20.0  # well under the 30 s window of Whisper-family models


def merge_chunks(chunks: list[dict], max_len: float) -> list[tuple[int, int]]:
    """Greedily join consecutive speech regions while the span stays below max_len."""
    out: list[list[int]] = []
    for c in chunks:
        if out and (c["end"] - out[-1][0]) / SR <= max_len:
            out[-1][1] = c["end"]
        else:
            out.append([c["start"], c["end"]])
    return [(s, e) for s, e in out]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--audio-dir", required=True)
    ap.add_argument("--data", required=True)
    ap.add_argument("--work-dir", required=True)
    a = ap.parse_args()

    scripts = {}
    with open(a.data, encoding="utf-8") as f:
        for line in f:
            j = json.loads(line)
            scripts[j["id"]] = j
    work = Path(a.work_dir)
    seg_dir = work / "segments"
    seg_dir.mkdir(parents=True, exist_ok=True)
    vad = VadOptions(
        min_silence_duration_ms=400, speech_pad_ms=200, max_speech_duration_s=MAX_SEGMENT_S
    )

    rows = []
    for path in sorted(Path(a.audio_dir).glob("SYN-*.*")):
        cid = path.stem
        audio = decode_audio(str(path), sampling_rate=SR)
        chunks = get_speech_timestamps(audio, vad)
        segs = []
        for k, (s, e) in enumerate(merge_chunks(chunks, MAX_SEGMENT_S)):
            s, e = max(0, s - SR // 10), min(len(audio), e + SR // 10)
            out = seg_dir / f"{cid}_{k:02d}.wav"
            sf.write(out, audio[s:e].astype(np.float32), SR, subtype="PCM_16")
            segs.append({"path": str(out), "start": s / SR, "end": e / SR})
        rows.append(
            {
                "id": cid,
                "type": scripts[cid]["type"],
                "duration": len(audio) / SR,
                "segments": segs,
                "reference": scripts[cid]["input"],
            }
        )
        print(f"{cid}: {len(audio) / SR:6.1f}s -> {len(segs)} segments")

    with open(work / "manifest.jsonl", "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    total = sum(r["duration"] for r in rows)
    nseg = sum(len(r["segments"]) for r in rows)
    print(f"{len(rows)} recordings, {total / 60:.1f} min, {nseg} segments")


if __name__ == "__main__":
    main()
