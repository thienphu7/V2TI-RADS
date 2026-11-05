"""Vietnamese text normalisation for ASR scoring.

Reference scripts use digits ("17 chấm 5", "KT", "T4", "1/3") while models emit
anything from digits to upper-case number words, so both sides are mapped to one
spoken form before WER is computed.
"""

import re
import unicodedata

DIGITS = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
NUMBER_WORDS = set(DIGITS) | {"mười", "mươi", "trăm", "nghìn", "linh", "chấm", "phần"}
FILLERS = {"ừm", "ờm", "ờ", "ừ", "à", "ạ", "ơ", "ưm", "hmm", "ừa", "um", "ah", "uh"}
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7}

# Old-style tone placement ("hoá") -> new style ("hóa").
_TONE_FIX = {
    "oá": "óa", "oà": "òa", "oả": "ỏa", "oã": "õa", "oạ": "ọa",
    "oé": "óe", "oè": "òe", "oẻ": "ỏe", "oẽ": "õe", "oẹ": "ọe",
    "uý": "úy", "uỳ": "ùy", "uỷ": "ủy", "uỹ": "ũy", "uỵ": "ụy",
}  # fmt: skip

# Domain phrases whose words count towards the term error rate.
TERMS = [
    "rất giảm âm", "giảm âm", "đồng âm", "tăng âm", "hỗn hợp", "vi vôi hóa", "vôi hóa",
    "lấm tấm", "đuôi sao chổi", "tirads", "rốn hạch", "bao giáp", "sát eo", "nang",
    "thùy phải", "thùy trái", "vuông góc", "song song", "không đồng nhất", "bờ không đều",
    "bờ đều", "giới hạn rõ", "hạch", "nhân đặc", "tổ chức đặc",
]  # fmt: skip


def int_to_words(n: int) -> str:
    """Spell a non-negative integer below 10000 in Vietnamese."""
    if n < 10:
        return DIGITS[n]
    if n < 20:
        return "mười" + ("" if n == 10 else " " + DIGITS[n % 10])
    if n < 100:
        tens, unit = divmod(n, 10)
        return f"{DIGITS[tens]} mươi" + ("" if unit == 0 else " " + DIGITS[unit])
    if n < 1000:
        hundreds, rest = divmod(n, 100)
        out = f"{DIGITS[hundreds]} trăm"
        if rest == 0:
            return out
        return out + (" linh " + DIGITS[rest] if rest < 10 else " " + int_to_words(rest))
    thousands, rest = divmod(n, 1000)
    out = f"{int_to_words(thousands)} nghìn"
    return out if rest == 0 else out + " " + int_to_words(rest)


def _number(m: re.Match[str]) -> str:
    whole, frac = m.group(1), m.group(2)
    if len(whole) > 4 or (len(whole) > 1 and whole[0] == "0"):
        # "171461" or "04" is read digit by digit
        return " " + " ".join(DIGITS[int(d)] for d in whole) + " "
    out = int_to_words(int(whole))
    if frac:
        # "0.04" -> "không chấm không bốn"; leading zeros are read out
        zeros = len(frac) - len(frac.lstrip("0"))
        rest = frac.lstrip("0")
        parts = ["không"] * zeros + ([int_to_words(int(rest))] if rest else [])
        out += " chấm " + " ".join(parts)
    return f" {out} "


def _canonical_numbers(tokens: list[str]) -> list[str]:
    """Merge colloquial and formal number readings ("bốn lăm" == "bốn mươi lăm")."""
    out: list[str] = []
    for i, t in enumerate(tokens):
        prev = out[-1] if out else ""
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        if t in ("lăm", "nhăm"):
            t = "năm"
        elif t == "mốt" and prev in NUMBER_WORDS:
            t = "một"
        elif t == "tư" and prev in NUMBER_WORDS:
            t = "bốn"
        elif t == "bẩy":
            t = "bảy"
        elif t == "lẻ" and prev == "trăm":
            t = "linh"
        elif t == "ngàn":
            t = "nghìn"
        if t == "mươi" and nxt in [*DIGITS[1:], "mốt", "tư", "lăm", "nhăm", "bẩy"]:
            continue
        out.append(t)
    return out


def normalize(text: str) -> str:
    """Map a transcript to lower-case spoken-form tokens separated by single spaces."""
    s = unicodedata.normalize("NFC", text or "").lower()
    for old, new in _TONE_FIX.items():
        s = s.replace(old, new)
    s = re.sub(r"\bti[\s\-]*r(?:ads?|át|at)(?![^\W\d_])", " tirads ", s)
    s = re.sub(r"\bacr\s*-?\s*tirads\b", " tirads ", s)
    s = re.sub(r"\bk\s*t\b|\bca\s+tê\b", " kích thước ", s)  # "KT" is read either way
    s = re.sub(r"\bt\s*([1-5])\b", r" tê \1 ", s)
    s = re.sub(r"\bnhóm\s+(vii|vi|iv|v|iii|ii|i)\b", lambda m: f"nhóm {ROMAN[m.group(1)]}", s)
    s = re.sub(r"(\d+)\s*/\s*(\d+)", r"\1 phần \2", s)
    s = re.sub(r"(?<=\d)\s*[x\u00d7]\s*(?=\d)", " nhân ", s)  # \u00d7 is the multiplication sign
    s = re.sub(r"\s[x\u00d7]\s", " nhân ", s)
    s = re.sub(r"(\d+)(?:[.,](\d+))?", _number, s)
    s = s.replace("phẩy", "chấm")
    s = re.sub(r"[^\w\s]|_", " ", s)
    tokens = [t for t in s.split() if t not in FILLERS]
    return " ".join(_canonical_numbers(tokens))


def mark_positions(tokens: list[str]) -> dict[str, set[int]]:
    """Return reference token positions that are numbers, domain terms or TI-RADS values."""
    num: set[int] = set()
    for i, t in enumerate(tokens):
        if t in NUMBER_WORDS and t != "không":
            num.add(i)
    for i, t in enumerate(tokens):  # "không" is a digit only next to other number words
        if t == "không" and ((i - 1) in num or (i + 1) in num):
            num.add(i)
    term: set[int] = set()
    for phrase in TERMS:
        p = phrase.split()
        for i in range(len(tokens) - len(p) + 1):
            if tokens[i : i + len(p)] == p:
                term.update(range(i, i + len(p)))
    tr: set[int] = set()
    for i, t in enumerate(tokens[:-1]):
        if t in ("tirads", "tê") and tokens[i + 1] in DIGITS[1:6]:
            tr.add(i + 1)
    return {"num": num, "term": term, "tr": tr}
