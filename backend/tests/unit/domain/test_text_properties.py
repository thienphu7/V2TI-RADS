"""Spoken numbers: every size a report can hold, said each usual way, comes back as itself."""

import unicodedata

import pytest
from hypothesis import given
from hypothesis import strategies as st

from app.domain.common.extraction_result import SegmentInput
from app.domain.common.text import (
    clean_text,
    format_number,
    rejoin_split_numbers,
    syllable_distance,
    tokenize,
    with_digits,
)
from app.domain.tirads.dictation.extraction import extract
from tests.unit.domain.properties import RULES

UNITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]


def spoken(n: int) -> list[str]:
    """How 1 to 999 is said, with the usual variants of the last digit."""
    if n < 10:
        return [UNITS[n]]
    if n < 100:
        tens, unit = divmod(n, 10)
        head = "mười" if tens == 1 else f"{UNITS[tens]} mươi"
        if unit == 0:
            return [head]
        last = {1: ["một"] if tens == 1 else ["mốt", "một"], 4: ["bốn", "tư"], 5: ["lăm"]}
        return [f"{head} {u}" for u in last.get(unit, [UNITS[unit]])]
    hundreds, rest = divmod(n, 100)
    head = f"{UNITS[hundreds]} trăm"
    if rest == 0:
        return [head]
    if rest < 10:
        return [f"{head} linh {UNITS[rest]}", f"{head} lẻ {UNITS[rest]}"]
    return [f"{head} {r}" for r in spoken(rest)]


def values(text: str) -> list[float | None]:
    return [t.value for t in tokenize(text)]


def test_every_whole_number_is_read_as_said() -> None:
    for n in range(1, 1000):
        for words in spoken(n):
            assert values(f"kích thước {words} mm")[2:] == [n, None], words


def test_every_decimal_is_read_as_said() -> None:
    for n in range(1, 100):
        for tenth in range(1, 10):
            for words in spoken(n):
                for point in ("chấm", "phẩy"):
                    said = f"{words} {point} {UNITS[tenth]}"
                    assert values(said) == [float(f"{n}.{tenth}")], said
            assert values(f"{n},{tenth}") == values(f"{n}.{tenth}") == [float(f"{n}.{tenth}")]


SIZE = st.integers(10, 999).map(lambda n: n / 10)


def say(value: float) -> str:
    whole, tenth = divmod(round(value * 10), 10)
    return spoken(whole)[0] + (f" chấm {UNITS[tenth]}" if tenth else "")


@given(sizes=st.lists(SIZE, min_size=3, max_size=3), times=st.sampled_from(["nhân", "x"]))
@RULES
def test_a_dictated_nodule_size_is_the_size_in_the_report(sizes: list[float], times: str) -> None:
    words = f" {times} ".join(say(v) for v in sizes)
    line = f"thùy phải 1/3 giữa có nhân đặc kích thước {words} mm"
    found = extract([SegmentInput(id="s", text=line)]).suggestions["nodules.1.size"].value
    assert found == dict(zip(("length_mm", "width_mm", "ap_mm"), sizes, strict=True)), line


@given(sizes=st.lists(SIZE, min_size=3, max_size=3), cut=st.integers(1, 2))
@RULES
def test_a_size_cut_by_a_pause_is_one_size(sizes: list[float], cut: int) -> None:
    said = [say(v) for v in sizes]
    first = "có nhân đặc kích thước " + " nhân ".join(said[:cut])
    lines = [first, "nhân " + " nhân ".join(said[cut:]) + " mm"]
    joined = rejoin_split_numbers(lines)
    assert len(joined) == 2
    assert [v for v in values(" ".join(joined)) if v is not None] == sizes


def test_two_and_three_decimals() -> None:
    for tenth in range(10):
        for last in range(1, 10):
            digits = f"{UNITS[tenth]} {UNITS[last]}"
            assert values(f"không chấm {digits}") == [float(f"0.{tenth}{last}")], digits
            # above 1 mm a second digit is the next number, except after a zero
            above = [6.0 + last / 100] if tenth == 0 else [float(f"6.{tenth}"), last]
            assert values(f"sáu chấm {digits}") == above, digits
            if tenth:
                for words in spoken(tenth * 10 + last):
                    assert values(f"sáu chấm {words}") == [float(f"6.{tenth}{last}")], words
    assert values("không chấm không không năm") == [0.005]
    assert values("sáu chấm không năm bảy") == [6.05, 7]
    assert values("không chấm năm sáu chấm hai") == [0.5, 6.2]


# a pause inside "mười | bốn chấm bốn" could as well be between two sizes: left as it was heard
AMBIGUOUS = ("mười", "mươi")


@pytest.mark.parametrize(
    "sizes", [(11, 9.5, 14.4), (4.2, 20, 7), (25, 31.5, 8.1), (10.5, 15, 21), (5, 5, 5)]
)
def test_a_size_is_the_same_wherever_the_pause_falls(sizes: tuple[float, ...]) -> None:
    words = [*" nhân ".join(say(v) for v in sizes).split(), "mm"]
    for cut in range(1, len(words)):
        before, after = words[:cut], words[cut:]
        if before[-1] in AMBIGUOUS and after[0] in ("một", "hai", "ba", "bốn", "sáu"):
            continue
        joined = rejoin_split_numbers([f"kích thước {' '.join(before)}", " ".join(after)])
        assert [v for t in joined for v in values(t) if v is not None] == list(sizes), joined


@given(st.text(alphabet="aăâoôơuưyeêiáàảãạóòỏõọúùủũụéèẻẽẹhntcg .,", max_size=40))
@RULES
def test_cleaning_twice_changes_nothing_more(text: str) -> None:
    once = clean_text(text)
    assert clean_text(once) == once
    assert clean_text(unicodedata.normalize("NFD", text)) == once


@given(st.text(max_size=60))
@RULES
def test_no_text_breaks_the_reader(text: str) -> None:
    extract([SegmentInput(id="a", text=text), SegmentInput(id="b", text=f"có nhân đặc {text}")])
    with_digits(text, years=True)


@pytest.mark.parametrize(("old", "new"), [("hoá", "hóa"), ("thuỷ", "thủy"), ("toàn", "toàn")])
def test_old_tone_marks_are_moved(old: str, new: str) -> None:
    assert clean_text(old) == new


@given(value=st.integers(1, 99999).map(lambda n: n / 100))
@RULES
def test_a_written_number_reads_back_as_itself(value: float) -> None:
    assert values(format_number(value)) == [value]


@given(a=st.sampled_from(["nốt", "nhân", "bờ", "đều", "xa", "sa", "trái"]),
       b=st.sampled_from(["nốt", "nhân", "bờ", "đều", "xa", "sa", "chái"]))  # fmt: skip
@RULES
def test_a_syllable_sounds_like_itself_and_as_far_both_ways(a: str, b: str) -> None:
    assert (syllable_distance(a, b) == 0) == (a == b)
    assert syllable_distance(a, b) == syllable_distance(b, a)
