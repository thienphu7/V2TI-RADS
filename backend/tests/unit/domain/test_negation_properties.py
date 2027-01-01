"""Denied findings in every wording: a denial never becomes a finding, a finding never a denial.

Each finding of the vocabulary is put into each way of denying or stating it. What the sentences
mean needs no physician; how often each is said does, and is not claimed here.
"""

import itertools

import pytest

from app.domain.common.extraction_result import SegmentInput
from app.domain.lungrads.negation import NORMAL, lung_denials
from app.domain.tirads.dictation.denial import denied_words, refuted
from app.domain.tirads.dictation.extraction import extract
from app.forms import pack_ontology
from app.schemas.findings import Evidence, Suggestion

DENIALS = [
    "không {}", "không có {}", "không thấy {}", "không ghi nhận {}", "không phát hiện {}",
    "không kèm {}", "không còn {}", "không còn thấy {}", "không hề có {}", "không thấy có {}",
    "chưa thấy {}", "chưa có {}", "chưa ghi nhận {}", "chưa phát hiện {}",
    "không có dấu hiệu {}", "không thấy dấu hiệu {}", "không thấy hình ảnh {}",
    "không ghi nhận hình ảnh {}",
]  # fmt: skip

# --- TI-RADS: the rules -----------------------------------------------------------------------
NODULE = "thùy phải 1/3 giữa có nhân đặc giảm âm"
FOCI = [
    "vi vôi hóa", "vôi hóa", "vôi hóa thô", "vôi hóa viền", "vôi hóa ngoại vi", "nốt tăng âm",
    "nốt tăng âm lấm tấm", "các chấm tăng âm", "đuôi sao chổi lớn",
]  # fmt: skip
MARGINS = ["xâm lấn vỏ bao", "phá vỡ vỏ bao", "xâm lấn ra ngoài tuyến giáp", "bờ đa cung",
           "bờ không đều", "bờ tua gai"]  # fmt: skip
SHAPES = ["trục vuông góc", "trục lớn vuông góc", "cao hơn rộng", "chiều cao lớn hơn chiều rộng"]
NOTHING = {"nodules.1.echogenic_foci": ["none"]}


def said(*lines: str) -> dict[str, object]:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    return {k: v.value for k, v in result.suggestions.items()}


PLAIN = said(NODULE)


def added(*lines: str) -> dict[str, object]:
    return {k: v for k, v in said(NODULE, *lines).items() if k not in PLAIN}


@pytest.mark.parametrize("finding", [*FOCI, *MARGINS, *SHAPES])
def test_a_denied_thyroid_finding_is_not_read_as_present(finding: str) -> None:
    assert added(finding)  # said plainly, it is read
    for denial in DENIALS:
        if denial == "không {}" and finding.startswith(("bờ", "chiều")):
            continue  # a correction: "bờ đều, à không, bờ không đều"
        words = denial.format(finding)
        assert added(words) in ({}, NOTHING), words
        # nor does it hide what is said next
        assert added(words, "trục song song").get("nodules.1.shape") == "wider_than_tall", words


@pytest.mark.parametrize("finding", ["bờ không đều", "chiều cao lớn hơn chiều rộng"])
def test_no_as_a_correction_denies_nothing(finding: str) -> None:
    assert added(f"bờ đều trục song song à không {finding}").items() >= added(finding).items()


@pytest.mark.parametrize("finding", ["vi vôi hóa", "vôi hóa", "nốt tăng âm", "chấm tăng âm"])
def test_denied_foci_are_read_as_no_foci(finding: str) -> None:
    for denial in DENIALS:
        if (denial, finding) != ("không {}", "chấm tăng âm"):  # "không chấm": a decimal
            assert added(denial.format(finding)) == NOTHING, denial


def test_a_finding_after_a_denied_one_is_kept() -> None:
    for first, second in itertools.product(DENIALS, ["có vôi hóa thô", "có nốt vôi hóa thô"]):
        words = f"{first.format('vi vôi hóa')}, {second}"
        assert added(words)["nodules.1.echogenic_foci"] == ["macrocalcifications"], words


@pytest.mark.parametrize("what", ["nhân", "nốt", "nốt khu trú", "khối bất thường", "nang"])
def test_a_denied_nodule_opens_none(what: str) -> None:
    for denial in DENIALS:
        if denial == "không {}":
            continue  # nobody says "không nhân"; "không" may be a digit there
        found = said(f"thùy trái {denial.format(what)}")
        assert not [k for k in found if k.startswith("nodules.")], (denial, found)


@pytest.mark.parametrize(
    ("finding", "key", "value"),
    [
        ("xâm lấn vỏ bao", "nodule.margin", "extrathyroidal_extension"),
        ("phá vỡ bao giáp", "nodule.margin", "extrathyroidal_extension"),
        ("trục vuông góc", "nodule.shape", "taller_than_wide"),
        ("chiều cao lớn hơn chiều rộng", "nodule.shape", "taller_than_wide"),
    ],
)
def test_the_llm_is_refuted_in_every_wording_of_the_denial(finding, key, value) -> None:
    for denial in DENIALS:
        if denial == "không {}" and finding.startswith("chiều"):
            continue
        words = denied_words([NODULE, denial.format(finding)])
        found = refuted(key, value, None, words)
        assert found is not None and found.value == value, denial
        # said anywhere else, it stands
        assert not denied_words([denial.format(finding), f"nhân thứ hai {finding}"]), denial


def _foci_rule(phrase: str, value: list[str]) -> Suggestion:
    e = Evidence(
        segment_id="s", quote=phrase, phrase=phrase, rule="r", rule_label="", source="rules"
    )
    return Suggestion(path="nodules.1.echogenic_foci", value=value, evidence=e)


def test_what_the_rules_denial_of_foci_takes_from_the_llm() -> None:
    foci, open_ = "nodule.echogenic_foci", "nodule.foci_unspecified"
    all_ = ["punctate_echogenic_foci", "macrocalcifications", "large_comet_tail"]
    every = _foci_rule("không vôi hóa", ["none"])
    only_punctate = _foci_rule("không có vi vôi hóa", ["none"])
    assert refuted(foci, all_, every, {}).value == all_[:2]
    assert refuted(foci, all_, only_punctate, {}).value == all_[:1]
    assert refuted(open_, True, every, {}).value is True
    assert refuted(open_, False, every, {}) is None
    assert refuted(open_, True, only_punctate, {}) is None
    assert refuted(foci, all_, _foci_rule("vi vôi hóa", all_[:1]), {}) is None
    assert refuted(foci, all_, None, {}) is None
    assert refuted("nodule.locations", all_, every, {}) is None


# --- Lung-RADS: the quote of the LLM ------------------------------------------------------------
STATED = [
    "{}", "có {}", "thấy {}", "hình ảnh {}", "{} mức độ nhẹ", "{} không đặc hiệu",
    "không loại trừ {}", "chưa loại trừ {}", "chưa thể loại trừ {}", "không thể loại trừ {}",
    "{}, không thay đổi so với phim cũ", "{}, không tiến triển", "{} nhưng không tăng kích thước",
    "{} không kèm hạch", "{} không rõ nguyên nhân",
]  # fmt: skip
CASES = [
    (form, key, value, words)
    for form in ("lungrads-2022", "lungrads-2026")
    for key in NORMAL
    if key in pack_ontology("data/forms", form)[0].fields
    for value, option in pack_ontology("data/forms", form)[0].values_of(key).items()
    if value not in NORMAL[key]
    for words in option.say
]


def test_every_lung_finding_is_denied_by_a_denial_and_only_by_one() -> None:
    assert len(CASES) > 80
    for form, key, value, words in CASES:
        onto = pack_ontology("data/forms", form)[0]
        check = lung_denials(onto)
        found = [value] if onto.fields[key].kind == "multi" else value
        for denial in [*DENIALS, "{}: không có", "loại trừ {}"]:
            quote = denial.format(words)
            assert check.denied(key, found, quote), (key, quote)
            assert check.denied_part(key, found, quote) == found, (key, quote)
        for statement in STATED:
            quote = statement.format(words)
            assert not check.denied(key, found, quote), (key, quote)
            assert check.denied_part(key, found, quote) is None, (key, quote)


def test_of_two_lung_findings_only_the_denied_one_goes() -> None:
    onto = pack_ontology("data/forms", "lungrads-2022")[0]
    check = lung_denials(onto)
    key = "lungs.other_findings"
    say = {v: o.say[0] for v, o in onto.values_of(key).items() if o.say}
    for (a, a_words), (b, b_words) in itertools.permutations(say.items(), 2):
        if a_words in b_words or b_words in a_words:
            continue
        for quote in (f"có {a_words}, không {b_words}", f"không có {b_words}, có {a_words}"):
            assert check.denied_part(key, [a, b], quote) == [b], quote
