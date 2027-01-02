"""Speech stand-in: one tone per line of ui/e2e/lines.json, and engines that turn it back.

Line ``n`` is a tone of ``300 + 40 * n`` Hz. A transcript then shows which audio arrived, was lost
or was heard twice, which a fake engine with a fixed answer cannot.
"""

import array
import asyncio
import itertools
import json
import math
from collections.abc import Sequence
from pathlib import Path

from app.adapters.asr.elevenlabs import Line
from app.adapters.asr.fake import FakeAsrEngine

ROOT = Path(__file__).resolve().parents[3]
LINES: list[str] = json.loads((ROOT / "ui" / "e2e" / "lines.json").read_text(encoding="utf-8"))
RATE = 16000
BLOCK = RATE // 50  # 20 ms
LOUD = 400  # mean amplitude; the test tone is far above, silence is 0
MIN_BLOCKS = 10  # 200 ms: shorter pieces are the edge of a tone cut in two
MAX_GAP_BLOCKS = 10  # 200 ms: a busy browser may drop a little audio inside a tone


def heard(pcm: bytes) -> list[Line]:
    """The lines whose tones are in the audio, with their times."""
    samples = array.array("h")
    samples.frombytes(pcm[: len(pcm) - len(pcm) % 2])
    lines: list[Line] = []
    pieces: list[tuple[int, int]] = []  # loud blocks without a break, [start, end)
    for i in range(len(samples) // BLOCK):
        block = samples[i * BLOCK : (i + 1) * BLOCK]
        if sum(map(abs, block)) / BLOCK > LOUD:
            if pieces and pieces[-1][1] == i:
                pieces[-1] = (pieces[-1][0], i + 1)
            else:
                pieces.append((i, i + 1))
    end, last = 0, -1  # of the line before
    for start, stop in pieces:
        if stop - start < MIN_BLOCKS:
            continue
        tone = samples[(start + 1) * BLOCK : (stop - 1) * BLOCK]
        turns = sum(1 for a, b in itertools.pairwise(tone) if (a < 0) != (b < 0))
        n = round((turns * RATE / (2 * len(tone)) - 300) / 40)
        if not 0 <= n < len(LINES):
            continue
        if n == last and start - end <= MAX_GAP_BLOCKS:
            lines[-1] = Line(LINES[n], lines[-1].start_s, stop * BLOCK / RATE)
        else:
            lines.append(Line(LINES[n], start * BLOCK / RATE, stop * BLOCK / RATE))
        end, last = stop, n
    return lines


class ToneAsr(FakeAsrEngine):
    """Local engine: one utterance at a time."""

    name = "e2e-local"

    async def transcribe(self, audio: bytes, sample_rate_hz: int, context: str = "") -> str:
        lines = await asyncio.to_thread(heard, audio)
        return " ".join(line.text for line in lines)


class ToneCloud(ToneAsr):
    """Cloud engine: the whole pass at once."""

    name = "e2e-cloud"
    is_cloud = True

    async def transcribe_lines(
        self, audio: bytes, sample_rate_hz: int, terms: Sequence[str] | None = None
    ) -> list[Line]:
        return await asyncio.to_thread(heard, audio)


def speech(*lines: int, tone_s: float = 0.8, pause_s: float = 1.1) -> bytes:
    """What the microphone sends when the lines are read one after the other."""
    pcm = array.array("h")
    for n in lines:
        step = 2 * math.pi * (300 + 40 * n) / RATE
        pcm.extend(int(6000 * math.sin(step * i)) for i in range(int(tone_s * RATE)))
        pcm.extend([0] * int(pause_s * RATE))
    return pcm.tobytes()
