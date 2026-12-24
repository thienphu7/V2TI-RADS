"""Dates of a prior exam as physicians write and say them, and the kind of exam they imply.

Reads the value of a date field, never the transcript (ADR 0012 §2). A date that is not complete
and certain reads as None, so that a reminder asks for it; nothing is guessed.
"""

import re
from datetime import date

from app.domain.lungrads.models import FollowUpType

_ISO = re.compile(r"(\d{4})-(\d{1,2})-(\d{1,2})(?:T.*)?")
_DMY = re.compile(r"(\d{1,2})\s*[/.-]\s*(\d{1,2})\s*[/.-]\s*(\d{4})")
_LEAD = re.compile(r"^(?:vào\s+)?(?:ngày|hôm)\s+")
_DAY_LEAD = re.compile(r"^(?:mùng|mồng)\s+")

_DIGITS = {
    "không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5, "lăm": 5,
    "nhăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
}  # fmt: skip
_MONTHS = {"giêng": 1, "chạp": 12}
_THOUSAND = r"(?:nghìn|ngàn)"


def _two_digits(words: list[str]) -> int | None:
    """0-99 as said: "năm", "mười hai", "hai mươi mốt", "hai lăm", or written in digits."""
    if len(words) == 1 and words[0].isdecimal():
        return int(words[0])
    if words[:1] == ["mười"]:
        tens, rest = 1, words[1:]
    elif len(words) >= 2 and words[0] in _DIGITS and words[1] == "mươi":
        tens, rest = _DIGITS[words[0]], words[2:]
    elif len(words) == 2:
        tens, rest = _DIGITS.get(words[0], -1), words[1:]  # "hai lăm" = 25
        if tens < 1:
            return None
    else:
        tens, rest = 0, words
    if not rest:
        return tens * 10 if tens else None
    if len(rest) > 1 or rest[0] not in _DIGITS:
        return None
    return tens * 10 + _DIGITS[rest[0]]


def _year(text: str) -> int | None:
    """A year in four digits, said as a number ("hai nghìn hai mươi sáu") or digit by digit."""
    if text.isdecimal():
        return int(text) if len(text) == 4 else None
    if m := re.fullmatch(rf"hai {_THOUSAND}(?: không trăm)?(?: (?:linh|lẻ))?(?: (.+))?", text):
        rest = _two_digits(m.group(1).split()) if m.group(1) else 0
        return None if rest is None or rest > 99 else 2000 + rest
    words = text.split()
    if len(words) == 4 and all(w in _DIGITS for w in words):
        return int("".join(str(_DIGITS[w]) for w in words))
    return None


def _spoken(text: str) -> tuple[int, int, int] | None:
    """(year, month, day) of "25 tháng 8 năm 2026" with any part in digits or words."""
    day_text, month_word, rest = text.partition(" tháng ")
    if not month_word:
        return None
    day = _two_digits(_DAY_LEAD.sub("", day_text).split())
    # "năm" is both "year" and "five": take the only split that gives a month and a year
    found = set()
    for m in re.finditer(r"(?:,\s*|\s+)năm\s+|,\s*", rest):
        month_text, year = rest[: m.start()].strip(), _year(rest[m.end() :].strip())
        month = _MONTHS.get(month_text) or _two_digits(month_text.split())
        if month and year and 1 <= month <= 12:
            found.add((year, month))
    if day is None or len(found) != 1:
        return None
    year, month = found.pop()
    return year, month, day


def parse_date(text: str) -> date | None:
    """A date as YYYY-MM-DD, DD/MM/YYYY or spoken Vietnamese; None when incomplete or unclear."""
    text = " ".join(text.casefold().split()).strip(" .:")
    text = _LEAD.sub("", text)
    if m := _ISO.fullmatch(text.upper()):
        parts: tuple[int, int, int] | None = (int(m[1]), int(m[2]), int(m[3]))
    elif m := _DMY.fullmatch(text):
        parts = (int(m[3]), int(m[2]), int(m[1]))
    else:
        parts = _spoken(text)
    if parts is None:
        return None
    try:
        return date(*parts)
    except ValueError:
        return None


def printed_date(text: str) -> str:
    """The date as the department writes it (DD/MM/YYYY).

    One already written with day first, or one that cannot be read, is printed as it is.
    """
    text = text.strip()
    found = None if _DMY.fullmatch(text) else parse_date(text)
    return found.strftime("%d/%m/%Y") if found else text


# Longest interval, in days, read as each scheduled follow-up: half way to the next one. The ACR
# gives the schedule (1-3, 3, 6, 12 months) and no tolerance; physician to confirm.
_KIND_LIMITS = (
    (59, FollowUpType.FU_1_3M),
    (136, FollowUpType.FU_3M),
    (273, FollowUpType.FU_6M),
)


def follow_up_kind(days: int, after_category_0: bool = False) -> FollowUpType:
    """The scheduled follow-up an interval comes closest to.

    A repeat within 4.5 months of a category 0 is the 1-3 month one.
    """
    kind = next((k for limit, k in _KIND_LIMITS if days <= limit), FollowUpType.ANNUAL)
    if after_category_0 and kind is FollowUpType.FU_3M:
        return FollowUpType.FU_1_3M
    return kind
