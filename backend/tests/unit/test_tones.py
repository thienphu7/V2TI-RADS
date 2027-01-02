"""The speech stand-in of the browser tests: one line per tone, also when a busy browser skips."""

import pytest

from tests.e2e.tones import LINES, RATE, heard, speech


@pytest.mark.parametrize("gap_ms", [0, 19, 40, 150])
def test_a_short_gap_inside_a_tone_is_still_one_line(gap_ms) -> None:
    audio = speech(2, 4)
    at = int(0.26 * RATE) * 2
    audio = audio[:at] + bytes(2 * (RATE * gap_ms // 1000)) + audio[at:]
    assert [line.text for line in heard(audio)] == [LINES[2], LINES[4]]


def test_audio_sent_twice_is_heard_twice() -> None:
    assert [line.text for line in heard(speech(2) + speech(2))] == [LINES[2], LINES[2]]
