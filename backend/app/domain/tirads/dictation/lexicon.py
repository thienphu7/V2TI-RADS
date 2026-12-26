"""Vietnamese dictation phrases mapped to ACR TI-RADS values and report fields.

Phrase -> value vocabulary is read from the pack's ontology.yaml; this module adds the
grammar around it. Patterns run on the canonical token stream from ``text.tokenize``: lower-case
words, numbers written as ``#<index>`` and transcript segment boundaries as ``|``. Rules marked
``fuzzy`` match frequent ASR confusions observed in the benchmark; the UI says the match
was approximate.
"""

import re
from dataclasses import dataclass
from enum import StrEnum

from app.forms.tirads import get_ontology

N = r"#\d+"
# the word that names each side of the neck (lobe values right / left)
SIDE_WORDS = {"right": "phải", "left": "trái"}
# what opens a nodule in a dictated sentence, and a third as written / as read out
OPEN_NODULE = "có nhân"
THIRD_WRITTEN, THIRD_SPOKEN = "1/3", "một phần ba"


class EventKind(StrEnum):
    """What a matched phrase means to the extractor's state machine."""

    LOBE = "lobe"
    SEGMENT = "segment"
    DETAIL = "detail"
    NODULE = "nodule"
    NON_MASS = "non_mass"
    COMPOSITION = "composition"
    PREDOMINANT = "predominant"
    ECHOGENICITY = "echogenicity"
    GLAND_TEXTURE = "gland_texture"
    SHAPE = "shape"
    MARGIN = "margin"
    BOUNDARY = "boundary"
    FOCI = "foci"
    FOCI_UNSPECIFIED = "foci_unspecified"
    IGNORE = "ignore"
    TIRADS = "tirads"
    NUMBERS = "numbers"
    VOLUME = "volume"
    VASCULARITY = "vascularity"
    MOBILITY = "mobility"
    LYMPH = "lymph"
    LYMPH_NORMAL = "lymph_normal"
    CONCLUSION = "conclusion"
    COMPARISON = "comparison"
    POSTOP = "postop"
    POSTOP_REMNANT = "postop_remnant"
    POSTOP_BED = "postop_bed"


@dataclass(frozen=True)
class Rule:
    """One phrase pattern. ``value`` None means the value comes from a capture group."""

    id: str
    kind: EventKind
    pattern: str
    value: str | None = None
    fuzzy: bool = False


# "nhân" between numbers is "x"; "nhân khác" / "nhân thứ 2" / "nhân số 2" is the next nodule
_UNIT = r"(?:nhân(?! khác| thứ | số )|x|và|mm|cm|ml|mi li mét|mi li|xen ti mét|phân)"

# How ASR models write "TI-RADS" before the level (round-1 benchmark transcripts and the
# held-out recordings, 2026-11-17). They only count when a level 1-5 follows (extraction.py).
_TR_HEARD = [
    r"(?:tê|tây|t|tia|tri áp|iraq|tiger|triad|krat|thilat)",
    # one word: "tirap", "tiras", "tirace", "tigras", "pirat", "tyrat", "tinas", and from
    # gipformer1.5 (held-out, 2026-11-19) "tidat", "tiros"
    r"(?:t|th|p)[iy]g?r[aáeé]\w{0,3}|t[iy]n?as|t[iy]d[aá]t|t[iy]r[oô]s",
    # two words: "tia rách", "tê đát", "tỷ đắt", "thi đáp", "tim rách", "tuy lát", "tri rét"
    r"(?:t[iíýỷỳ]|tia|thi|thì|tuy|tim|tin|tiêu|tri|tê|tư|tỉ)"
    r" (?:r[aáạắ]\w*|rét|đ[aáắấ]\w*|t[aáé]t|lát|rất|thắt|thát)",
    # Zipformer letter artefacts: "ts", "tw", "tắt", "tim f"
    r"(?:tắt|ts|tw|tp|twp|ths|tim(?: [fh]| st)?|thi [fh])",
]
# the correction word between two levels ("3 à 4"); ASR also writes it "a" or "á"
_TR_FIX = r"(?:à|a|á|hay)"


def _comet_tail_focus(focus: str, artifact: str) -> str:
    """A focus with a large comet tail, which an utterance boundary may cut anywhere.

    Decision (owner, 2026-12-02): in a cyst, "chấm tăng âm kèm (xảo ảnh) đuôi sao chổi (lớn)" is
    the comet-tail artifact alone, neither punctate foci nor the echogenicity of the cyst
    ("bên trong có chấm. | Tăng âm kèm đuôi sao chổi lớn" in the manual test).
    """
    cut = r"(?: \|)?"
    return (
        rf"(?:các )?(?:{focus}){cut} tăng âm(?: (?:lấm tấm|nhỏ|dạng chấm|vi thể))?{cut}"
        rf" (?:có |kèm (?:theo )?|có kèm (?:theo )?)(?:{artifact} )?đuôi sao chổi(?: lớn)?"
    )


def _r(kind: EventKind, value: str | None, pattern: str, fuzzy: bool = False) -> Rule:
    return Rule(
        id=f"{kind}:{value}:{len(pattern)}", kind=kind, pattern=pattern, value=value, fuzzy=fuzzy
    )


# Echogenic foci a negation can list ("không thấy vôi hóa hay nốt tăng âm"): the ontology's "none"
# phrases. Heard: gipformer writes "vôi hóa" as "phôi hóa"; "vi vôi hóa" as the ontology's ASR
# forms.
_FOCUS = r"(?:vi )?vôi hóa|(?:các )?(?:nốt|chấm) tăng âm(?: (?:lấm tấm|nhỏ|dạng chấm|vi thể))?"
_FOCUS_HEARD = rf"{_FOCUS}|(?:vi )?phôi hóa|vi (?:vô|mô|voi|vui) hóa"


# How a finding is denied, up to its name: "không", "chưa ghi nhận", "không thấy hình ảnh". Every
# rule about a denied finding starts with it, so that no wording of the denial leaves the finding
# standing ("chưa thấy vi vôi hóa" was read as punctate foci until 2026-12-26).
_VERB = r"(?:hề|còn|thấy|có|kèm|ghi nhận|phát hiện)"
_SIGN = r"(?: (?:dấu hiệu|hình ảnh))?"
_DENIED = rf"(?:không|chưa)(?: {_VERB})*{_SIGN}"
# before words nobody denies with a bare "không": there it corrects ("bờ đều à không bờ không đều")
_DENIED_BY_VERB = rf"(?:không|chưa)(?: {_VERB})+{_SIGN}"

# A denied capsule break or vertical shape: names no feature, and refutes an LLM that read one
DENIED_EXTENSION = (
    rf"{_DENIED} (?:xâm lấn(?: phá vỡ)?|phá vỡ)(?: ra)?(?: ngoài)?"
    r" (?:vỏ bao|bao giáp|bao tuyến|tuyến giáp)"
)
DENIED_VERTICAL = (
    rf"{_DENIED} (?:trục(?: lớn)? vuông góc|cao hơn rộng)"
    rf"|{_DENIED_BY_VERB} (?:chiều cao lớn hơn chiều rộng|chiều rộng nhỏ hơn chiều cao)"
)
_DENIED_MARGIN = (
    rf"{_DENIED_BY_VERB} bờ (?:đa cung|thùy múi|múi|chia thùy|không đều|tua gai|gai|nham nhở)"
)

# words that may say either of them, in any wording: then a denial elsewhere refutes nothing
MAY_SAY_EXTENSION = r"xâm lấn|phá vỡ"
MAY_SAY_VERTICAL = r"vuông góc|cao hơn rộng|lớn hơn|rộng nhỏ hơn"
# "không vôi hóa" denies every calcification, "không có vi vôi hóa" only the punctate foci; ASR
# writes the word before "hóa" in several ways
ANY_CALCIFICATION = r"(?<!\bvi )\b\w+ hóa\b"


def _negated_foci(items: str) -> str:
    """A negation followed by a focus, or a list of them joined by "hay" / "hoặc" / "và"."""
    return rf"{_DENIED} (?:{items})(?: (?:hay|hoặc|và) (?:{items}))*"


def _vocab(kind: EventKind, field_key: str) -> list[Rule]:
    """Phrase rules of one ontology field: its patterns, then its ASR confusions (fuzzy)."""
    values = get_ontology().field(field_key).values
    exact = [_r(kind, v, pat) for v, val in values.items() for pat in val.patterns]
    fuzzy = [_r(kind, v, pat, fuzzy=True) for v, val in values.items() for pat in val.asr]
    return exact + fuzzy


K = EventKind
# Grammar (where a nodule starts, numbers, sections, lymph nodes) is written here; the
# vocabulary (which phrase means which value) comes from the ontology via _vocab.
RULES: list[Rule] = [
    # location
    *_vocab(K.LOBE, "nodule.lobe"),
    _r(K.SEGMENT, None, rf"{N} phần {N} (trên|giữa|dưới)"),
    _r(K.SEGMENT, None, r"(?:cực|phần) (trên|dưới)"),
    # a third whose place word was lost or misheard ("một phần ba giới") is never a size
    # (decision, owner, 2026-12-02); with its place word the longer rule above wins
    _r(K.IGNORE, None, rf"{N} phần {N}"),
    *_vocab(K.SEGMENT, "nodule.segment"),
    _r(K.DETAIL, None, r"(sát (?:eo|bao giáp|bao tuyến|vỏ bao)(?: phía (?:trước|sau))?)"),
    # non-mass lesion: described like a nodule but never given a TI-RADS level
    *_vocab(K.NON_MASS, "nodule.kind"),
    # "không thấy nhân", "không có khối bất thường": a negated nodule opens none; matched from
    # "không", so it wins over the nodule start inside it
    _r(
        K.IGNORE,
        None,
        rf"{_DENIED_BY_VERB}(?: các| bất kỳ)? (?:nhân|nốt|khối|nang)"
        r"(?: (?:khu trú|bất thường|nào|giáp))?",
    ),
    # a negated feature names nothing: "chưa thấy phá vỡ vỏ bao", "không cao hơn rộng". Matched
    # from "không" / "chưa", so it wins over the feature phrase inside it
    _r(K.IGNORE, None, DENIED_EXTENSION),
    _r(K.IGNORE, None, DENIED_VERTICAL),
    _r(K.IGNORE, None, _DENIED_MARGIN),
    # nodule start; "nốt tăng âm" / "nốt vôi hóa" inside a nodule is an echogenic focus, not a
    # new nodule ("có một nốt vôi hóa thô 1.2 mm" describes the nodule being read)
    _r(
        K.NODULE,
        None,
        rf"(?:có|thấy|xuất hiện) (?:{N} )?(nhân|nốt|khối|nang)(?! (?:tăng âm|vôi hóa|phôi hóa))",
    ),
    _r(K.NODULE, None, rf"(nhân|nốt) (?:thứ|số) (?:{N}|nhất)"),
    _r(K.NODULE, None, r"(nhân|nốt|khối) khác"),  # "một nhân khác": always another nodule
    _r(
        K.NODULE,
        None,
        r"(nhân|nốt|khối)(?= (?:đặc|hỗn hợp|giảm|rất|đồng|tăng|trống|dạng|bọt"
        r"|kích thước|đường kính|bờ|nang))",
    ),
    *_vocab(K.COMPOSITION, "nodule.composition"),
    *_vocab(K.PREDOMINANT, "nodule.predominant"),
    # parenchyma
    _r(
        K.GLAND_TEXTURE,
        None,
        r"nhu mô(?: tuyến giáp| tuyến| hai_thùy)?(?: (rất giảm âm|giảm âm|tăng âm|thô))?"
        r" (không đồng nhất|đồng nhất)",
    ),
    _r(
        K.GLAND_TEXTURE,
        None,
        r"nhu mô(?: tuyến giáp| tuyến| hai_thùy)? (rất giảm âm|giảm âm|tăng âm)",
    ),
    *_vocab(K.ECHOGENICITY, "nodule.echogenicity"),
    *_vocab(K.SHAPE, "nodule.shape"),
    *_vocab(K.MARGIN, "nodule.margin"),
    *_vocab(K.BOUNDARY, "nodule.definition"),
    # echogenic foci (additive)
    # "nốt tăng âm (lấm tấm) không kèm đuôi sao chổi lớn": the phrase only qualifies the focus
    # before it, which stays punctate (department convention, ADR 0007)
    _r(K.IGNORE, None, rf"{_DENIED} (?:xảo ảnh )?đuôi sao chổi(?: lớn)?"),
    # the negation covers the whole list: "không thấy vôi hóa hay nốt tăng âm bên trong" names no
    # focus, not "none" plus punctate foci (manual test 2026-12-02, K04). Matched from "không", so
    # it wins over the foci inside it
    *_vocab(K.FOCI, "nodule.echogenic_foci"),
    _r(K.FOCI, "none", _negated_foci(_FOCUS)),
    _r(K.FOCI, "none", _negated_foci(_FOCUS_HEARD), fuzzy=True),
    # after the vocabulary, so the phrase said in one piece keeps its exact rule; the ASR wrote
    # "chấm" as "chấn động" and "xảo ảnh" as "xào ảnh" / "sảo ảnh" (manual test, 2026-12-02)
    _r(K.FOCI, "large_comet_tail", _comet_tail_focus("nốt|chấm", "xảo ảnh")),
    _r(
        K.FOCI,
        "large_comet_tail",
        _comet_tail_focus("nốt|chấm|chấn động", "[xs][aàảáạã]o ảnh"),
        fuzzy=True,
    ),
    _r(K.FOCI_UNSPECIFIED, None, r"(?:có )?vôi hóa(?! (?:thô|lớn|cục|viền|vỏ|ngoại vi|vành|vòng))"),
    # TI-RADS stated by the physician; "3 à 4" keeps the correction
    _r(K.TIRADS, None, rf"tirads ({N})(?: (?:à|hay|hoặc|nhầm|à không) ({N}))?"),
    *[
        _r(K.TIRADS, None, rf"(?:{heard}) ({N})(?: {_TR_FIX} ({N}))?", fuzzy=True)
        for heard in _TR_HEARD
    ],
    # a volume the physician reads from the machine ("thể tích 4.7 ml"); never computed
    _r(K.VOLUME, None, rf"thể tích ({N})(?: (?:ml|mi li lít))?"),
    # sizes: up to five numbers with separators and units
    _r(
        K.NUMBERS,
        None,
        # "nhân" between numbers is "x"; "1 nhân khác" is another nodule, not a size
        rf"(?:(kích thước|đường kính) )?({N}(?: {_UNIT})*(?: {N}(?: {_UNIT})*){{0,4}})",
    ),
    # gland
    _r(
        K.VASCULARITY,
        None,
        r"tưới máu(?: mô tuyến| nhu mô| tuyến)?(?: trên doppler)? (bình thường|tăng mạnh|tăng)",
    ),
    *_vocab(K.VASCULARITY, "gland.vascularity"),
    _r(K.MOBILITY, None, r"di động (?:theo nhịp nuốt|tốt|khi nuốt)"),
    # lymph nodes
    _r(
        K.LYMPH_NORMAL,
        None,
        r"(?:không thấy|chưa thấy|không có|không phát hiện) hạch(?: cổ)?"
        r"(?: (?:bệnh lý|bất thường|to|nghi ngờ))?(?: vùng cổ)?(?: (hai_bên|bên phải|bên trái))?",
    ),
    _r(
        K.LYMPH_NORMAL,
        None,
        r"hạch(?: cổ)?(?: (hai_bên|phải|trái))? (?:bình thường|không to|không bất thường)",
    ),
    _r(  # "thấy" lost or misheard ("không ấy hạch bệnh lý"); the negation is what matters
        K.LYMPH_NORMAL,
        None,
        r"không (?:ấy|thầy|thấ|thây|thế)? ?hạch(?: cổ)?(?: (?:bệnh lý|bất thường|to|nghi ngờ))"
        r"(?: vùng cổ)?(?: (hai_bên|bên phải|bên trái))?",
        fuzzy=True,
    ),
    _r(K.LYMPH, None, r"hạch(?: cổ)?(?: (?:bên )?(phải|trái))?"),
    _r(K.IGNORE, None, rf"nhóm (?:{N}|i{{1,3}}|iv|v|vi{{1,2}})"),  # lymph node level, not a size
    # sections
    _r(K.CONCLUSION, None, r"kết luận"),
    _r(K.COMPARISON, None, r"so với (?:lần|kết quả|lần khám)(?: siêu âm)?(?: trước| cũ)?"),
    # post-operative
    *_vocab(K.POSTOP, "postop.procedure"),
    _r(K.POSTOP, None, r"(?:đã )?(?:phẫu thuật |mổ )?cắt (?:thùy|bán phần) (phải|trái)"),
    *_vocab(K.POSTOP_REMNANT, "postop.remnant"),
    _r(K.POSTOP_BED, None, r"giường tuyến giáp|vùng giường giáp|giường giáp"),
]

CompiledRule = tuple[Rule, re.Pattern[str]]


def compile_rule(rule: Rule) -> CompiledRule:
    """A rule with its pattern anchored on whole tokens of the canonical stream."""
    return rule, re.compile(rf"(?<![^\s|])(?:{rule.pattern})(?![^\s|])")


COMPILED: list[CompiledRule] = [compile_rule(rule) for rule in RULES]
