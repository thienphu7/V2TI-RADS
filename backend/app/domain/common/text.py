"""Canonical token stream for Vietnamese dictation.

ASR models emit numbers as words ("MƯỜI MỘT CHẤM NĂM"), typed text uses digits ("11.5",
"1/3", "KT", "T4"). Both are mapped to one form: lower-case words plus number tokens, so
the extractor sees "kích thước #11.5 nhân #9" either way.
"""

import re
import unicodedata
from dataclasses import dataclass

DIGIT_WORDS: dict[str, int] = {
    "không": 0, "một": 1, "mốt": 1, "hai": 2, "ba": 3, "bốn": 4, "tư": 4, "năm": 5,
    "lăm": 5, "nhăm": 5, "sáu": 6, "bảy": 7, "bẩy": 7, "tám": 8, "chín": 9,
}  # fmt: skip
_STARTERS = {"một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "bẩy", "tám", "chín"}
_AFTER_TENS = {
    "một",
    "mốt",
    "hai",
    "ba",
    "bốn",
    "tư",
    "năm",
    "lăm",
    "nhăm",
    "sáu",
    "bảy",
    "bẩy",
    "tám",
    "chín",
}
_COLLOQUIAL_UNITS = {"lăm": 5, "nhăm": 5, "mốt": 1, "tư": 4}
_DECIMAL = {"chấm", "phẩy"}
_DECIMAL_COMMA = re.compile(r"(\d),(\d)")
_DIGITS_RE = re.compile(r"\d+(?:\.\d+)?$")

# Old-style tone placement ("hoá") -> new style ("hóa").
_TONE_FIX = {
    "oá": "óa", "oà": "òa", "oả": "ỏa", "oã": "õa", "oạ": "ọa",
    "oé": "óe", "oè": "òe", "oẻ": "ỏe", "oẽ": "õe", "oẹ": "ọe",
    "uý": "úy", "uỳ": "ùy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy",
}  # fmt: skip
# Only an open syllable moves its tone ("hoá" -> "hóa"); before a final consonant or vowel the
# tone already sits on the second vowel in both styles ("toàn", "ngoài", "khuỷu" stay as they are).
_OLD_TONE = re.compile("(?:" + "|".join(_TONE_FIX) + r")(?![^\W\d_])")

# ASR slips inside a size, repaired by _repair_slips and marked approximate: "nhân" heard as one
# of _TIMES_HEARD ("nhầm" is not one: it is the correction word in "tirads 2 nhầm 3"), a filler
# before the decimal, "điểm" for "chấm". JOIN_MARK is the "x" rejoin_split_numbers puts between
# the dimensions of one size cut by an utterance boundary.
_TIMES_HEARD = {"nhưng", "ích", "ngày", "nghìn"}
_FILLERS = {"ờ", "ơ", "ừm", "ờm", "hờ"}
JOIN_MARK = "_x_"

# "T4" is a TI-RADS level in a thyroid report, a vertebra or a tumour stage in a lung one
_LEVEL_SHORTHAND = (re.compile(r"\bt\s?([1-5])\b"), r" tirads \1 ")

# Orthographic variants that mean the same thing; ASR confusions are handled in the lexicon
# instead, so the explanation can say a match was approximate.
_REWRITES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bacr\s*-?\s*(?=ti)"), " "),
    (re.compile(r"\bti[\s\-]*r(?:ads?|át|at)(?![^\W\d_])"), " tirads "),
    _LEVEL_SHORTHAND,
    (re.compile(r"\bk\s*t\b|\b(?:ka|ca) tê\b"), " kích thước "),  # "KT" read out
    (re.compile(r"(\d)\s*/\s*(\d)"), r"\1 phần \2"),
    (re.compile(r"(?<=\d)\s*[x\u00d7*]\s*(?=\d)"), " nhân "),
    (_DECIMAL_COMMA, r"\1.\2"),
    (re.compile(r"(\d)(mm|cm|ml)\b"), r"\1 \2"),
    # ASR hears "chấm" as "trăm" ("sáu trăm năm" for 6.5): thyroid sizes and volumes never
    # reach hundreds, and a real 605 would be read "sáu trăm linh năm"
    (
        re.compile(
            r"\b(một|hai|ba|bốn|năm|sáu|bảy|bẩy|tám|chín) trăm "
            r"(một|hai|ba|bốn|năm|sáu|bảy|bẩy|tám|chín)\b(?! mươi)"
        ),
        r"\1 chấm \2",
    ),
    (re.compile(r"\bhai bên\b"), " hai_bên "),
    (re.compile(r"\bhai thùy\b"), " hai_thùy "),
]
_PUNCT = re.compile(r"(?<!\d)\.|\.(?!\d)|[^\w\s.]")


@dataclass(frozen=True)
class Token:
    """A canonical word, or a number when ``value`` is set.

    ``approx`` marks a number read through a guess (an ASR slip repaired, two digits read as
    tens, a size joined across utterances), so the evidence can say the match was approximate.
    """

    text: str
    value: float | None = None
    approx: bool = False


def clean_text(text: str) -> str:
    """Lower-case NFC text with unified tone placement."""
    s = unicodedata.normalize("NFC", text).lower()
    return _OLD_TONE.sub(lambda m: _TONE_FIX[m.group(0)], s)


def tokenize(text: str, level_shorthand: bool = True) -> list[Token]:
    """Split dictation into canonical tokens with spoken numbers converted to values.

    ``level_shorthand``: read "T4" as "tirads 4". Only a TI-RADS form may ask for it.
    """
    s = clean_text(text)
    for rewrite in _REWRITES:
        if rewrite is _LEVEL_SHORTHAND and not level_shorthand:
            continue
        pattern, repl = rewrite
        s = pattern.sub(repl, s)
    # "hai_bên" / "hai_thùy" stay one word so "hai" is not read as a number
    words, repaired = _repair_slips(_PUNCT.sub(" ", s).split())
    return _convert_numbers(words, repaired)


def _repair_slips(words: list[str]) -> tuple[list[str], set[int]]:
    """Words with ASR slips inside sizes repaired, and the positions of the repaired words."""
    out: list[str] = []
    repaired: set[int] = set()
    for i, w in enumerate(words):
        prev = out[-1] if out else ""
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if w == JOIN_MARK or (w in _TIMES_HEARD and _is_number_word(prev) and _is_number_word(nxt)):
            repaired.add(len(out))
            out.append("nhân")
        elif w in _FILLERS and _is_number_word(prev) and nxt in _DECIMAL:
            repaired.add(len(out) - 1)  # the filler is dropped; the number around it is a guess
        elif w == "điểm" and _is_number_word(prev) and _is_number_word(nxt):
            repaired.add(len(out))
            out.append("chấm")
        else:
            out.append(w)
    return out, repaired


def _convert_numbers(words: list[str], repaired: set[int]) -> list[Token]:
    out: list[Token] = []
    pairs: list[tuple[int, float, float]] = []  # "hai chín chấm bốn": 29.4, or 2 and 9.4
    tens_volume: list[tuple[int, float, float]] = []  # "năm mươi ba chấm bảy": 53.7, or 50 and 3.7
    i = 0
    while i < len(words):
        start = i
        pair = _read_pair_before_decimal(words, i)
        if pair is not None:
            joined, first, second, i = pair
            pairs.append((len(out), first, second))
            out.append(Token("#", joined, approx=True))
            continue
        parsed = _read_number(words, i)
        if parsed is None:
            out.append(Token(words[i]))
            i += 1
            continue
        value, i = parsed
        if _is_tens_unit_decimal(words, start):
            tens = float(DIGIT_WORDS[words[start]] * 10)
            tens_volume.append((len(out), tens, round(value - tens, 3)))
        # a repaired "nhân" marks the number after it; a repaired word inside marks its own
        approx = bool(repaired & {start - 1, *range(start, i)})
        out.append(Token("#", value, approx=approx))
    splits = [
        (at, Token("#", a), Token("#", b)) for at, a, b in pairs if not _reads_as_tens(out, at)
    ]
    splits += [
        (at, Token("#", a, approx=True), Token("#", b, approx=True))
        for at, a, b in tens_volume
        if _ends_lobe_size(out, at)
    ]
    for at, head, tail in sorted(splits, key=lambda s: s[0], reverse=True):
        out[at : at + 1] = [head, tail]
    return out


def _is_tens_unit_decimal(words: list[str], i: int) -> bool:
    """Whether a number is read as "X mươi Y chấm Z" (X of 2 or more)."""
    return (
        i + 3 < len(words)
        and words[i] in _STARTERS
        and DIGIT_WORDS[words[i]] >= 2
        and words[i + 1] == "mươi"
        and words[i + 2] in _AFTER_TENS
        and words[i + 3] in _DECIMAL
    )


# the lobe a size belongs to ("thì / thủy / tùy phải" are ASR spellings of "thùy phải"); a word
# that opens a lesion between the lobe and the size makes it the lesion's size
_LOBE_WORDS = {"thùy", "thủy", "tùy", "thì"}
_LESION_WORDS = {"nhân", "nốt", "nang", "khối", "tổn", "hạch"}


def _ends_lobe_size(tokens: list[Token], at: int) -> bool:
    """Whether ``tokens[at]`` is the last number of a lobe size of at least three numbers.

    Decision D2 (owner, 2026-11-24): there "năm mươi ba chấm bảy" is the lobe length 50 and the
    volume 3.7 (dictated "13 nhân 11 nhân 50 3 phẩy 7"): no dictated lobe size has a decimal.
    """
    nxt = tokens[at + 1] if at + 1 < len(tokens) else None
    if nxt is not None and (nxt.value is not None or nxt.text in ("nhân", "x")):
        return False
    k, before = at - 1, 0
    while k >= 0 and (tokens[k].value is not None or tokens[k].text in _SIZE_GLUE):
        before += tokens[k].value is not None
        k -= 1
    if before < 2:
        return False
    for j in range(k, 0, -1):
        if tokens[j].text in _LESION_WORDS:
            return False
        if tokens[j].text in ("phải", "trái") and tokens[j - 1].text in _LOBE_WORDS:
            # "nốt thùy phải kích thước ...": a lesion named before the lobe, back to the last size
            m = j - 2
            while m >= 0 and tokens[m].value is None:
                if tokens[m].text in _LESION_WORDS:
                    return False
                m -= 1
            return True
    return False


def _read_pair_before_decimal(words: list[str], i: int) -> tuple[float, float, float, int] | None:
    """Read "hai chín chấm bốn" as 29.4, keeping the other reading (2 and 9.4) beside it."""
    if not (
        i + 3 < len(words)
        and words[i] in ("hai", "ba")
        and words[i + 1] in _STARTERS
        and words[i + 2] in _DECIMAL
        and words[i + 3] in DIGIT_WORDS
    ):
        return None
    tens = DIGIT_WORDS[words[i]] * 10 + DIGIT_WORDS[words[i + 1]]
    frac = _read_fraction(words, i + 3, tens)
    second = _read_number(words, i + 1)
    if frac is None or second is None:
        return None
    return float(f"{tens}.{frac[0]}"), float(DIGIT_WORDS[words[i]]), second[0], frac[1]


# words that may sit between the dimensions of one size
_SIZE_GLUE = {"nhân", "x", "và", "mm", "cm"}


def _reads_as_tens(tokens: list[Token], at: int) -> bool:
    """Whether the pair read at ``tokens[at]`` ("hai chín chấm bốn") stays one number, 29.4.

    It does when another dimension of the size is 10 mm or more, and when the size has no other
    dimension (decision, owner, 2026-12-02: "đường kính hai chín phẩy bốn" is 29.4). Among small
    dimensions it is two numbers: "KT ba hai chấm tám hai chấm chín" is 3 x 2.8 x 2.9.
    """
    others = _other_dimensions(tokens, at)
    return not others or max(others) >= 10


def _other_dimensions(tokens: list[Token], at: int) -> list[float]:
    """The other numbers of the size around ``tokens[at]``."""
    found: list[float] = []
    for step in (-1, 1):
        k = at + step
        while 0 <= k < len(tokens) and (
            tokens[k].value is not None or tokens[k].text in _SIZE_GLUE
        ):
            value = tokens[k].value
            if value is not None:
                found.append(value)
            k += step
    return found


def _is_digit_token(word: str) -> bool:
    return bool(_DIGITS_RE.match(word))


def _read_number(words: list[str], i: int) -> tuple[float, int] | None:
    n = len(words)
    integer = _read_integer(words, i, allow_pair=True)
    if integer is None:
        # "không chấm năm" = 0.5; a bare "không" is negation
        if not (words[i] == "không" and i + 2 < n and words[i + 1] in _DECIMAL):
            return None
        integer = (0, i + 1)
    value, j = integer
    if isinstance(value, float):  # already "11.5"
        return value, j
    if j + 1 < n and words[j] in _DECIMAL:
        frac = _read_fraction(words, j + 1, value)
        if frac is not None:
            digits, k = frac
            return float(f"{value}.{digits}"), k
    return float(value), j


def _read_integer(words: list[str], i: int, allow_pair: bool) -> tuple[int | float, int] | None:
    n = len(words)
    w = words[i]
    if _is_digit_token(w):
        return (float(w) if "." in w else int(w)), i + 1
    if w == "mười":
        value, j = 10, i + 1
        if j < n and words[j] in _AFTER_TENS:
            value += DIGIT_WORDS[words[j]]
            j += 1
        return value, j
    if w not in _STARTERS:
        return None
    d, j = DIGIT_WORDS[w], i + 1
    if j < n and words[j] == "trăm":
        value, j = d * 100, j + 1
        if j + 1 < n and words[j] in ("linh", "lẻ") and words[j + 1] in _STARTERS:
            return value + DIGIT_WORDS[words[j + 1]], j + 2
        rest = _read_integer(words, j, allow_pair=False) if j < n else None
        if rest is not None and isinstance(rest[0], int) and 10 <= rest[0] < 100:
            return value + rest[0], rest[1]
        return value, j
    if j < n and words[j] == "mươi":
        value, j = d * 10, j + 1
        if j < n and words[j] in _AFTER_TENS:
            value += DIGIT_WORDS[words[j]]
            j += 1
        return value, j
    if d >= 2 and j < n and words[j] in _COLLOQUIAL_UNITS:
        return d * 10 + _COLLOQUIAL_UNITS[words[j]], j + 1  # "bốn lăm" = 45
    if (
        allow_pair
        and d >= 2
        and j < n
        and words[j] in _STARTERS
        and not (j + 1 < n and words[j + 1] in _DECIMAL)
        and not (j + 1 < n and words[j + 1] in ("mươi", "trăm"))  # "năm | bốn mươi lăm"
    ):
        return d * 10 + DIGIT_WORDS[words[j]], j + 1  # colloquial "năm tám" = 58
    return d, j


def _read_fraction(words: list[str], j: int, integer: int) -> tuple[str, int] | None:
    n = len(words)
    w = words[j]
    if _is_digit_token(w) and "." not in w:
        return w, j + 1
    if w == "không":  # leading zeros are read out: "sáu chấm không năm" = 6.05
        digits, k = "0", j + 1
        while k < n and words[k] in DIGIT_WORDS and len(digits) < 3:
            digits += str(DIGIT_WORDS[words[k]])
            k += 1
            if digits[-1] != "0":
                break
        return digits, k
    if w == "mười" or (w in _STARTERS and j + 1 < n and words[j + 1] == "mươi"):
        compound = _read_integer(words, j, allow_pair=False)
        if compound is not None:
            return str(int(compound[0])), compound[1]
    if w not in DIGIT_WORDS:
        return None
    k = j + 1
    # volumes such as "không chấm năm sáu" (0.56) keep two decimals; sizes keep one
    if (
        integer == 0
        and k < n
        and words[k] in DIGIT_WORDS
        and not (k + 1 < n and words[k + 1] in _DECIMAL)
    ):
        return f"{DIGIT_WORDS[w]}{DIGIT_WORDS[words[k]]}", k + 1
    return str(DIGIT_WORDS[w]), k


def format_number(value: float) -> str:
    """Render a number the way reports write it (11.0 -> "11", 0.030 -> "0.03")."""
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


# -- "năm" the year ----------------------------------------------------------------------------
# "năm" is both "year" and "5". Read as 5, "ba mươi năm" (30 years) becomes 35 and "8 năm" two
# numbers. A year is marked before the numbers are read; where the words do not decide, "năm"
# stays a 5. TI-RADS does not ask for this: its prompt and rules were measured without it.
_YEAR = "năm_"
_YEAR_WORDS = re.compile(r"\d+(?:[.,]\d+)?|\w+|[^\w\s]")
_CALENDAR_YEAR = re.compile(r"(?:19|20)\d\d$")
_NAMES_A_YEAR = {"ngoái", "nay", "kia", "qua"}  # "năm ngoái"
_COUNTS_YEARS = {"hằng", "hàng", "mỗi", "từng", "nhiều", "vài", "mấy", "cả", "các"}
_PACK = {"gói", "bao"}
# before a count: a size or a position in the body, so the number goes on ("kích thước mười năm")
_BEFORE_A_FIVE = {
    "thước", "kt", "kính", "dày", "đặc", "nhân", "x", "chấm", "phẩy",
    "thùy", "số", "thứ", "sườn", "sống", "ngực",
}  # fmt: skip
# a number followed by one of these is a measurement, even when it resembles a calendar year
_MEASUREMENT_UNITS = {
    "mm", "cm", "ml", "li", "ly", "mi", "xen", "xăng", "milimet", "milimét", "centimet", "%",
}  # fmt: skip
# after it: a unit, another dimension, a decimal, an age ("sáu mươi năm tuổi")
_AFTER_A_FIVE = _MEASUREMENT_UNITS | {"nhân", "x", "chấm", "phẩy", "phần", "phân", "tuổi"}
# a duration: needed when "năm" could also be the last digit ("mười năm": 10 years or 15)
_BEFORE_A_DURATION = {
    "thuốc", "hút", "bỏ", "cai", "cách", "sau", "trong", "suốt", "dõi", "định", "tháng",
}  # fmt: skip
_AFTER_A_DURATION = {"trước", "nay", "qua", "liền", "gần"}
_ABOUT = {"được", "khoảng", "hơn", "gần", "tầm", "chừng", "đã", "lá", "đây", "là"}


def _mark_years(text: str) -> str:
    """Clean text with each "năm" that means a year marked, and spoken calendar years as digits."""
    s = clean_text(text)
    found = list(_YEAR_WORDS.finditer(s))
    words = [_DECIMAL_COMMA.sub(r"\1.\2", m.group()) for m in found]
    edits: list[tuple[int, int, str]] = []
    for i, word in enumerate(words):
        if word != "năm" or (edits and found[i].start() < edits[-1][1]):
            continue
        next_word = words[i + 1] if i + 1 < len(words) else ""
        calendar = (
            (int(next_word), i + 2)
            if _CALENDAR_YEAR.fullmatch(next_word)
            else _spoken_calendar_year(words, i + 1)
        )
        if calendar is not None:
            year, end = calendar
            if end < len(words) and words[end] in _MEASUREMENT_UNITS:
                continue  # "nốt số năm 2025 mm khối": 2025 is the volume
            edits.append((found[i].start(), found[end - 1].end(), f"{_YEAR} {year}"))
        elif _is_year(words, i):
            edits.append((found[i].start(), found[i].end(), _YEAR))
    for start, stop, new in reversed(edits):
        s = s[:start] + new + s[stop:]
    return s


def _spoken_calendar_year(words: list[str], i: int) -> tuple[int, int] | None:
    """Read "hai nghìn không trăm hai mươi sáu" or "hai không hai sáu" as 2026, and its end."""
    if words[i : i + 1] != ["hai"]:
        return None
    if words[i + 1 : i + 2] in (["nghìn"], ["ngàn"]):
        j = i + 2
        if words[j : j + 2] == ["không", "trăm"]:
            j += 2
        if j == len(words) or words[j] not in _NUMBER_WORDS:
            return 2000, j  # "hai nghìn [không trăm]" is complete without a remainder
        if words[j : j + 1] in (["linh"], ["lẻ"]):
            j += 1
    elif words[i + 1 : i + 2] == ["không"]:
        j = i + 2
    else:
        return None
    rest = _read_integer(words, j, allow_pair=True) if j < len(words) else None
    if rest is None or not isinstance(rest[0], int) or rest[0] > 99:
        return None
    return 2000 + rest[0], rest[1]


def _is_year(words: list[str], i: int) -> bool:
    """Whether the "năm" at ``i`` means a year."""
    before = words[i - 1] if i else ""
    after = words[i + 1] if i + 1 < len(words) else ""
    if before in _PACK | _COUNTS_YEARS:
        return True
    if before == "-" and i >= 2 and words[i - 2] in _PACK:  # "gói-năm"
        return True
    count = _count_before(words, i)
    if count is None:
        return after in _NAMES_A_YEAR and before != "thùy"
    k = count - 1
    while k >= 0 and words[k] in _ABOUT:
        k -= 1
    lead = words[k] if k >= 0 else ""
    if after in _AFTER_A_FIVE or lead in _BEFORE_A_FIVE:
        return False
    longer = _read_integer(words[: i + 1], count, allow_pair=True)
    if longer is None or longer[1] <= i:
        return True  # "8 năm", "ba mươi lăm năm": the number is complete without it
    return lead in _BEFORE_A_DURATION or after in _AFTER_A_DURATION


def _count_before(words: list[str], i: int) -> int | None:
    """Where the number (including its decimal part) ending before ``words[i]`` starts."""
    prefix = words[:i]
    for k in range(max(0, i - 6), i):
        number = _read_number(prefix, k)
        if number is not None and number[1] == i:
            return k
    return None


def with_digits(text: str, level_shorthand: bool = True, years: bool = False) -> str:
    """A dictated line as the rules read it: canonical words, spoken numbers as digits.

    "thùy phải kích thước mười một nhân năm tám" -> "thùy phải kích thước 11 nhân 58".
    ``level_shorthand`` as for ``tokenize``. ``years``: tell "năm" the year from "năm" the 5.
    """
    tokens = tokenize(_mark_years(text) if years else text, level_shorthand)
    return " ".join(
        "năm"
        if t.text == _YEAR
        else format_number(t.value)
        if t.value is not None
        else t.text.replace("_", " ")
        for t in tokens
    )


# -- numbers split by an utterance boundary ---------------------------------------------------
# The VAD cuts a long run of speech at 12 s, which can fall inside a size: "mười một chấm ba
# nhân mười | chấm ba nhân chín chấm hai". The two halves are read as one when the boundary is
# plainly inside a number: an operator ("chấm", "phẩy", "nhân", "x") on either side, or a word
# that cannot start a number ("bốn | mươi lăm"). Two bare
# numbers are left apart even when one looks unfinished: the VAD cuts at the quietest frame,
# which is usually a real pause, and "năm mươi | ba phẩy bảy" is a size of 50 and a volume
# of 3.7 far more often than 53.7 (both such joins on the benchmark were wrong).
_OPERATORS = {"chấm", "phẩy", "nhân", "x", *_TIMES_HEARD}
_NUMBER_WORDS = set(DIGIT_WORDS) | {"mười", "mươi", "trăm", "linh", "lẻ"}


def _is_number_word(word: str) -> bool:
    return word in _NUMBER_WORDS or _is_digit_token(word)


def _words(text: str) -> list[str]:
    s = clean_text(text)
    s = re.sub(r"^\s*[.,](?=\d)", " chấm ", s)  # "| .3" from digit-writing models
    s = re.sub(r"(?<=\d)[.,]\s*$", " chấm ", s)  # "11. |"
    return s.split()


def _bare(word: str) -> str:
    return word.strip(".,;:!?…")


def _leading_number_run(words: list[str], after_operator: bool) -> int:
    """How many leading words continue the number the previous utterance ended in."""
    i, n = 0, len(words)
    while i < n:
        w = _bare(words[i])
        if w in _OPERATORS:
            if not (i + 1 < n and _is_number_word(_bare(words[i + 1]))):
                break  # "nhân đặc": a new nodule, not a factor
        elif w == "không":
            # a digit only right after "chấm" ("sáu chấm | không năm"); otherwise a negation
            prev = _bare(words[i - 1]) if i else ("chấm" if after_operator else "")
            if prev not in _DECIMAL and not (i + 1 < n and _bare(words[i + 1]) in _DECIMAL):
                break
        elif not _is_number_word(w):
            break
        i += 1
        if words[i - 1] != _bare(words[i - 1]):
            break  # the run ends at punctuation
    return i


# "hai bên", "hai thùy": the side or the lobes, not the number 2
_NOT_A_NUMBER = {"bên", "thùy"}


def _continues(prev: list[str], cur: list[str]) -> bool:
    if not prev or not cur:
        return False
    last, first = _bare(prev[-1]), _bare(cur[0])
    nxt = _bare(cur[1]) if len(cur) > 1 else ""
    if prev[-1] != last:  # "... mười hai." ends a sentence
        return False
    if last in _OPERATORS:
        # "12 nhân | 10" continues; "không thấy nhân | hai bên ..." is the word nhân (nodule)
        before = _bare(prev[-2]) if len(prev) > 1 else ""
        return _is_number_word(before) and _is_number_word(first) and nxt not in _NOT_A_NUMBER
    if not _is_number_word(last):
        return False
    if first in ("mươi", "trăm", "linh", "lẻ"):
        return True  # these never start a number: "bốn | mươi lăm" is 45
    if last in ("mười", "mươi") and first in ("mốt", "lăm"):
        return True  # nor do these: "hai mươi | mốt mm" is 21
    if last in ("mười", "mươi") and first in _AFTER_TENS and nxt in ("nhân", "x", *_TIMES_HEARD):
        return True  # "kích thước mười | tám nhân mười sáu" is 18 x 16, not 10 and 8 x 16
    return first in _OPERATORS and _is_number_word(nxt)


def rejoin_split_numbers(texts: list[str]) -> list[str]:
    """Move the start of a number cut off by an utterance boundary back to the line before.

    Returns one text per input (a moved-out line may become empty), so callers keep their
    line-to-segment mapping. Lines that are not split inside a number are returned as given.
    """
    out = list(texts)
    words = [_words(t) for t in texts]
    last = 0  # the line before, skipping lines emptied by an earlier move
    for k in range(1, len(out)):
        prev, cur = words[last], words[k]
        # a number cut in two joins as it is; dimensions of one size join with "x" between
        glue: list[str] | None = None
        if _continues(prev, cur):
            glue = []
        elif _continues_size(prev, cur):
            glue = [JOIN_MARK]
        n = 0
        if glue is not None:
            n = _leading_number_run(cur, after_operator=_bare(prev[-1]) in _DECIMAL)
        if glue is not None and n:
            prev.extend([*glue, *cur[:n]])
            words[k] = cur[n:]
            out[last], out[k] = " ".join(prev), " ".join(words[k])
        if words[k]:
            last = k
    return out


_SIZE_OPENER = re.compile(r"(?:kích thước|đường kính|\bkt)\b")


def _continues_size(prev: list[str], cur: list[str]) -> bool:
    """A size of one or two numbers whose other dimensions start the next line.

    "kích thước 4.7 | 4.2 3.8 ..." continues; "kích thước năm mươi | ba phẩy bảy" (a size and
    a volume) does not: the next line must bring two numbers or more.
    """
    openers = list(_SIZE_OPENER.finditer(" ".join(prev)))
    if not openers or not cur:
        return False
    tail = [t for t in tokenize(" ".join(prev)[openers[-1].end() :]) if t.text not in _SIZE_GLUE]
    head = tokenize(" ".join(cur[: _leading_number_run(cur, after_operator=False)]))
    return (
        bool(tail)
        and all(t.value is not None for t in tail)
        and len(tail) <= 2
        and sum(t.value is not None for t in head) >= 2
    )


_TONE_MARKS = {"̀": 2, "́": 3, "̃": 4, "̉": 5, "̣": 6}
_ONSET = re.compile(r"(ngh|ng|nh|gh|gi|ch|tr|th|ph|kh|qu|[bcdđghklmnpqrstvx])?(.*)")
# onsets that ASR confuses for one another (Northern / Southern pronunciation, spelling)
_CLOSE_ONSETS = [
    {"s", "x"},
    {"gi", "d", "r", "v"},
    {"ch", "tr"},
    {"n", "l"},
    {"th", "t"},
    {"c", "k", "q"},
]


def _syllable_parts(syllable: str) -> tuple[str, str, int]:
    decomposed = unicodedata.normalize("NFD", syllable)
    tone = next((_TONE_MARKS[c] for c in decomposed if c in _TONE_MARKS), 1)
    base = unicodedata.normalize("NFC", "".join(c for c in decomposed if c not in _TONE_MARKS))
    match = _ONSET.match(base)
    assert match is not None  # the pattern matches any string
    return match.group(1) or "", match.group(2), tone


def _edit_distance(a: str, b: str) -> int:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        nxt = [i]
        for j, y in enumerate(b, 1):
            nxt.append(min(row[j] + 1, nxt[j - 1] + 1, row[j - 1] + (x != y)))
        row = nxt
    return row[-1]


def syllable_distance(a: str, b: str) -> float:
    """How differently two syllables sound (0 = the same).

    Onset 0 / 0.5 (a close pair) / 1, plus 0.7 per rhyme edit, plus 0.3 for another tone
    (closed-slot evaluation, 2026-11-15).
    """
    (onset_a, rhyme_a, tone_a), (onset_b, rhyme_b, tone_b) = _syllable_parts(a), _syllable_parts(b)
    if onset_a == onset_b:
        onset = 0.0
    elif any(onset_a in pair and onset_b in pair for pair in _CLOSE_ONSETS):
        onset = 0.5
    else:
        onset = 1.0
    return onset + 0.7 * _edit_distance(rhyme_a, rhyme_b) + (0.0 if tone_a == tone_b else 0.3)
