import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app.adapters.asr.biasing import GLOSSARY_PROMPT, HOTWORDS
from app.domain.dictation.commands import DEFAULT_WAKE_WORD, Command, CommandGate, route

WAKE = DEFAULT_WAKE_WORD
T0 = datetime(2026, 11, 15, 8, 0, tzinfo=UTC)
# reading scripts of the benchmark cases and what the two ASR engines made of the recordings
CASES = Path(__file__).resolve().parents[4] / "eval" / "slm" / "data" / "cases.jsonl"


def say(gate: CommandGate, text: str, at_s: float, duration_s: float = 1.0):
    """Route an utterance that starts ``at_s`` seconds into the session."""
    started = T0 + timedelta(seconds=at_s)
    return gate.route(text, started, started + timedelta(seconds=duration_s))


@pytest.mark.parametrize(
    ("spoken", "command"),
    [
        ("Trợ lý ơi, nhân tiếp theo.", Command.NEXT_NODULE),
        ("TRỢ LÝ ƠI CHUYỂN SANG NHÂN TIẾP THEO", Command.NEXT_NODULE),
        ("trợ lí ơi nhân trước", Command.PREVIOUS_NODULE),
        ("chợ lý ơi nhân trước", Command.PREVIOUS_NODULE),  # tr heard as ch
        ("trợlý ơi dừng ghi", Command.PAUSE_RECORDING),
        ("trợ lý ơi nốt tiếp theo", Command.NEXT_NODULE),
        ("trợ lý ơi quay lại nốt trước", Command.PREVIOUS_NODULE),
        ("trợ lý ơi dừng ghi", Command.PAUSE_RECORDING),
        ("trợ lý ơi tiếp tục ghi", Command.RESUME_RECORDING),
        ("trợ lý ơi tiếp tục", Command.RESUME_RECORDING),
        ("trợ lý ơi hoàn tắc", Command.UNDO),  # a wrong tone from the ASR
        ("Trợ lý ôi xem trước", Command.PREVIEW),
        ("trợ lý ơi in báo cáo", Command.FINISH),
    ],
)
def test_wake_word_then_a_known_phrase_is_a_command(spoken: str, command: Command) -> None:
    routed = route(spoken, WAKE)
    assert (routed.command, routed.before, routed.after) == (command, "", "")
    assert routed.wake


@pytest.mark.parametrize(
    "content",
    [
        "nhân tiếp theo ở thùy phải kích thước mười hai nhân chín",
        "nhân trước đây đã chọc hút",
        "tiếp tục theo dõi sau sáu tháng",
        "hoàn tất",
        "in báo cáo",
        "có vi vôi hóa, vi vôi hóa rải rác",
        "trợ lý nhân tiếp theo",
        "bác sĩ trợ lý đã xem",
        "ơi nhân tiếp theo",
        "tirads bốn",
        GLOSSARY_PROMPT,
        *HOTWORDS,
    ],
)
def test_without_the_wake_word_everything_is_content(content: str) -> None:
    routed = route(content, WAKE)
    assert not routed.wake
    assert routed.command is None
    assert routed.before == content


def test_content_around_a_command_is_kept() -> None:
    routed = route("bờ đều, Trợ lý ơi nhân tiếp theo. Nhân đặc giảm âm", WAKE)
    assert routed.before == "bờ đều,"
    assert routed.command is Command.NEXT_NODULE
    assert routed.heard == "Trợ lý ơi nhân tiếp theo."
    assert routed.after == "Nhân đặc giảm âm"


def test_longest_phrase_wins() -> None:
    routed = route("trợ lý ơi tiếp tục ghi nhân đặc", WAKE)
    assert routed.command is Command.RESUME_RECORDING
    assert routed.after == "nhân đặc"


@pytest.mark.parametrize(
    "spoken", ["trợ lý ơi mở cửa giúp tôi", "trợ lý ơi", "trợ lý ơi nhân tiếp"]
)
def test_wake_word_without_a_known_phrase_is_held_back(spoken: str) -> None:
    routed = route(spoken, WAKE)
    assert routed.wake
    assert routed.command is None
    assert routed.heard == spoken
    assert (routed.before, routed.after) == ("", "")
    assert routed.waiting == (spoken == "trợ lý ơi")


def test_command_after_a_pause_following_the_wake_word() -> None:
    gate = CommandGate(WAKE, window_s=5.0)
    assert say(gate, "bờ đều Trợ lý ơi", at_s=0).waiting
    routed = say(gate, "Nhân tiếp theo.", at_s=3.0)
    assert (routed.command, routed.heard, routed.before) == (
        Command.NEXT_NODULE,
        "Nhân tiếp theo.",
        "",
    )
    # the wait is used up: the same words are content again
    assert say(gate, "nhân tiếp theo", at_s=5.0).command is None


def test_wait_for_a_command_ends_with_the_window() -> None:
    gate = CommandGate(WAKE, window_s=5.0)
    say(gate, "trợ lý ơi", at_s=0)
    routed = say(gate, "nhân tiếp theo", at_s=6.5)
    assert (routed.wake, routed.before) == (False, "nhân tiếp theo")


@pytest.mark.parametrize(
    "content", ["nhân tiếp theo ở thùy phải", "nhân đặc giảm âm", "tiếp tục theo dõi"]
)
def test_while_waiting_only_a_whole_phrase_is_a_command(content: str) -> None:
    gate = CommandGate(WAKE, window_s=5.0)
    say(gate, "trợ lý ơi", at_s=0)
    routed = say(gate, content, at_s=2.0)
    assert (routed.wake, routed.before) == (False, content)


def test_benchmark_dictation_never_contains_the_wake_word() -> None:
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines()]
    texts = [t for c in cases for t in (*c["input"].splitlines(), *c["asr"].values())]
    assert len(texts) > 2000  # guards against an emptied or moved data file
    assert [t for t in texts if route(t, WAKE).wake] == []


def test_no_benchmark_report_line_is_a_whole_command_phrase() -> None:
    # what could fire in the window after a wake word the ASR made up
    cases = [json.loads(line) for line in CASES.read_text(encoding="utf-8").splitlines()]
    hits = []
    for line in (ln for c in cases for ln in c["input"].splitlines()):
        gate = CommandGate(WAKE, window_s=5.0)
        say(gate, "trợ lý ơi", at_s=0)
        if say(gate, line, at_s=2.0).wake:
            hits.append(line)
    assert hits == []


def test_an_empty_wake_word_turns_commands_off() -> None:
    assert route("trợ lý ơi nhân tiếp theo", "").before == "trợ lý ơi nhân tiếp theo"
