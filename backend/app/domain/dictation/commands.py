"""Voice commands spoken into the dictation stream.

Everything the physician says is report content unless it follows the wake word ("Trợ lý ơi").
An utterance is split into three parts: the text before the wake word (content), the wake word
with the command after it, and the text after the command (content again):

    "bờ đều trợ lý ơi nhân tiếp theo nhân đặc giảm âm"
     ^content ^command                 ^content

A command is one of the fixed phrases below, matched whole right after the wake word; a word
inside a sentence never triggers one. When the wake word is heard but no phrase follows, the
rest of the utterance is held back (``command`` is None) and shown to the physician, who can
send it to the report: it is neither written nor dropped silently.

The physician often pauses after the wake word, and the VAD then ends the utterance there.
``CommandGate`` keeps one session's state for that: after the wake word alone, the next
utterance is a command when it starts within the window and is exactly one of the phrases;
anything else is content as usual.

Matching ignores case, punctuation and tone marks, since the ASR engines often get a tone
wrong ("hoàn tác" / "hoàn tắc") and write the wake word in several ways ("trợ lý ơi", "Trợ lí ơi",
"chợ lý ơi").
"""

import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum


class Command(StrEnum):
    """What the workspace can be told to do."""

    NEXT_NODULE = "next_nodule"
    PREVIOUS_NODULE = "previous_nodule"
    PAUSE_RECORDING = "pause_recording"
    RESUME_RECORDING = "resume_recording"
    UNDO = "undo"
    PREVIEW = "preview"
    FINISH = "finish"


_PHRASES: dict[Command, tuple[str, ...]] = {
    # the report says "nhân", the workspace tabs say "nốt": both are accepted
    Command.NEXT_NODULE: tuple(
        phrase.format(noun)
        for noun in ("nhân", "nốt")
        for phrase in (
            "{} tiếp theo",
            "{} kế tiếp",
            "sang {} tiếp theo",
            "chuyển sang {} tiếp theo",
        )
    ),
    Command.PREVIOUS_NODULE: tuple(
        phrase.format(noun)
        for noun in ("nhân", "nốt")
        for phrase in ("{} trước", "về {} trước", "quay lại {} trước")
    ),
    Command.PAUSE_RECORDING: ("dừng ghi", "tạm dừng", "tạm dừng ghi"),
    Command.RESUME_RECORDING: ("tiếp tục", "tiếp tục ghi", "ghi tiếp"),
    Command.UNDO: ("hoàn tác", "bỏ câu vừa rồi", "xóa câu vừa rồi"),
    Command.PREVIEW: ("xem trước", "xem bản in"),
    # opens the finalize dialog, where the physician confirms by hand
    Command.FINISH: ("in báo cáo", "hoàn tất", "hoàn tất báo cáo"),
}
# What the physician says before a command, unless V2T_VOICE_WAKE_WORD names another. Plain
# Vietnamese words, which the ASR engines write reliably; a made-up name ("ViVi") was not.
DEFAULT_WAKE_WORD = "trợ lý ơi"
# the wake word is at most this many ASR words
_MAX_WAKE_WORDS = 4


def _key(word: str) -> str:
    """A word reduced to what the match compares: lower-case letters and digits, no tones."""
    s = unicodedata.normalize("NFD", word.lower().replace("đ", "d"))
    return "".join(c for c in s if c.isalnum())


def _phrase(text: str) -> tuple[str, ...]:
    return tuple(k for k in map(_key, text.split()) if k)


_GRAMMAR: list[tuple[tuple[str, ...], Command]] = sorted(
    ((_phrase(p), command) for command, phrases in _PHRASES.items() for p in phrases),
    key=lambda entry: -len(entry[0]),  # longest first: "tiếp tục ghi" before "tiếp tục"
)


@dataclass(frozen=True)
class Routed:
    """One utterance split into content and an optional command."""

    before: str  # content said before the wake word (the whole text when there is none)
    wake: bool = False
    command: Command | None = None  # None with ``wake``: the wake word, then no known command
    heard: str = ""  # the wake word and what was taken as the command, as recognised
    after: str = ""  # content said after the command
    # the wake word ended the utterance: the command may be the next utterance
    waiting: bool = False


def route(text: str, wake_word: str) -> Routed:
    """Split a final transcript; without the wake word all of it is content."""
    words = text.split()
    keyed = [(k, i) for i, k in enumerate(map(_key, words)) if k]
    keys = [k for k, _ in keyed]
    span = _find_wake(keys, "".join(_phrase(wake_word)))
    if span is None:
        return Routed(before=text)
    start, end = span
    before = " ".join(words[: keyed[start][1]])
    matched = _match(keys[end:])
    if matched is None:
        heard = " ".join(words[keyed[start][1] :])
        return Routed(before=before, wake=True, heard=heard, waiting=end == len(keys))
    command, length = matched
    last = keyed[end + length - 1][1]
    return Routed(
        before=before,
        wake=True,
        command=command,
        heard=" ".join(words[keyed[start][1] : last + 1]),
        after=" ".join(words[last + 1 :]),
    )


class CommandGate:
    """Routes the utterances of one dictation session, in the order they were spoken."""

    def __init__(self, wake_word: str, window_s: float) -> None:
        """Create a gate; an empty wake word turns commands off."""
        self._wake_word = wake_word
        self._window = timedelta(seconds=window_s)
        self._waiting_until: datetime | None = None

    def route(self, text: str, started: datetime, ended: datetime) -> Routed:
        """Split one final transcript, given when its audio started and ended."""
        waiting = self._waiting_until is not None and started <= self._waiting_until
        self._waiting_until = None
        routed = route(text, self._wake_word)
        if routed.waiting:
            self._waiting_until = ended + self._window
        if routed.wake or not waiting:
            return routed
        keys = [k for k in map(_key, text.split()) if k]
        matched = _match(keys)
        # stricter than after the wake word in the same breath: the whole utterance must be
        # the phrase, so a report line that merely starts like one stays content
        if matched is None or matched[1] != len(keys):
            return routed
        return Routed(before="", wake=True, command=matched[0], heard=text)


def _match(keys: list[str]) -> tuple[Command, int] | None:
    """The command whose phrase starts ``keys`` and how many words it took."""
    for phrase, command in _GRAMMAR:
        if tuple(keys[: len(phrase)]) == phrase:
            return command, len(phrase)
    return None


def _find_wake(keys: list[str], wake: str) -> tuple[int, int] | None:
    """First run of words that spell the wake word, however the ASR spaced it."""
    if not wake:
        return None
    wake = _wake_key(wake)
    for start in range(len(keys)):
        joined = ""
        for end in range(start, min(start + _MAX_WAKE_WORDS, len(keys))):
            joined += _wake_key(keys[end])
            if joined == wake:
                return start, end + 1
            if not wake.startswith(joined):
                break
    return None


def _wake_key(key: str) -> str:
    """A word of the wake word with the spellings the ASR mixes up made one: y/i, ch/tr."""
    key = key.replace("y", "i")
    return "tr" + key[2:] if key.startswith("ch") else key
