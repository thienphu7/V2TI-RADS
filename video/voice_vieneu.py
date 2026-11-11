"""Generate the narration clips of the intro film with VieNeu-TTS (local, CPU).

Run through ``voice.mjs`` (``npm run voice``), which supplies the package with ``uv``.
"""

import json
import sys
from pathlib import Path

from vieneu import Vieneu

VOICE = "Ngọc Huyền"


def main() -> None:
    """Write one WAV per narration line (or only the 1-based line numbers given as arguments)."""
    here = Path(__file__).parent
    lines = json.loads((here / "src" / "narration.json").read_text(encoding="utf-8"))
    only = {int(arg) for arg in sys.argv[1:]}
    out_dir = here / "out" / "voice"
    out_dir.mkdir(parents=True, exist_ok=True)
    tts = Vieneu(backend="onnx")
    for number, line in enumerate(lines, start=1):
        if only and number not in only:
            continue
        audio = tts.infer(line.get("say", line["text"]), voice=VOICE)
        tts.save(audio, str(out_dir / f"{number:02d}.wav"))
        sys.stdout.write(f"{number:02d} {line['text']}\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
