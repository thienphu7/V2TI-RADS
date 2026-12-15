"""Write the synthetic dictations of dictations.json as WAV files with VieNeu-TTS (local, CPU).

Run through ``dictation.mjs`` (``npm run dictation``), which supplies the package with ``uv``.
Output: video/out/dictation/<case>-NN.wav, one file per line; dictation.mjs joins them.
"""

import json
from pathlib import Path

from vieneu import Vieneu

VOICE = "Ngọc Huyền"


def main() -> None:
    """Synthesise every line of every case."""
    here = Path(__file__).parent
    cases = json.loads((here / "dictations.json").read_text(encoding="utf-8"))
    out_dir = here.parent / "out" / "dictation"
    out_dir.mkdir(parents=True, exist_ok=True)
    tts = Vieneu(backend="onnx")
    for case, spec in cases.items():
        if case.startswith("_"):
            continue
        for number, line in enumerate(spec["lines"], start=1):
            tts.save(tts.infer(line, voice=VOICE), str(out_dir / f"{case}-{number:02d}.wav"))
            print(f"{case} {number:02d} {line}", flush=True)


if __name__ == "__main__":
    main()
