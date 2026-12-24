"""The enrollment reading: built from the rules' own words, compared with what ASR heard."""

from app.domain.common.extraction_result import SegmentInput
from app.domain.tirads.dictation.enrollment import (
    PhraseStatus,
    analyse_reading,
    enrollment_script,
)
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.dictation.voice import VOICE_FIELDS, VariantProblem
from app.forms.tirads import get_ontology


def script_text() -> str:
    return " ".join(line.text for line in enrollment_script().lines)


def heard(*swaps: tuple[str, str]) -> str:
    """The script as ASR might write it: each (said, written) replaced once, in order."""
    text = script_text()
    for said, written in swaps:
        assert said in text
        text = text.replace(said, written, 1)
    return text


def by_status(results, status: PhraseStatus) -> list[tuple[str, str]]:
    return [(r.phrase.text, r.heard) for r in results if r.status is status]


def test_script_uses_only_rule_phrases_and_reads_back_as_built() -> None:
    script = enrollment_script()
    result = extract(
        [SegmentInput(id=f"s{i}", text=line.text) for i, line in enumerate(script.lines)]
    )
    for n, line in enumerate(script.lines, 1):
        for p in line.phrases:
            assert p.field_key in VOICE_FIELDS
            assert p.text in line.text  # the phrase is read inside its block
            got = result.suggestions[f"nodules.{n}.{p.field_key.split('.', 1)[1]}"].value
            assert got == p.value or (isinstance(got, list) and p.value in got)
    assert 120 <= script.word_count <= 155  # the full version: about 60-70 s of dictation


def test_script_covers_every_closed_value_the_profile_can_learn() -> None:
    covered = {(p.field_key, p.value) for line in enrollment_script().lines for p in line.phrases}
    onto = get_ontology()
    for field in VOICE_FIELDS:
        for value in onto.field(field).values:
            if (field, value) not in enrollment_script().left_out:
                assert (field, value) in covered, (field, value)


def test_a_perfect_reading_proposes_nothing() -> None:
    results = analyse_reading(enrollment_script(), script_text())
    assert {r.status for r in results} == {PhraseStatus.HEARD}


def test_mishearings_become_proposals_known_confusions_or_refusals() -> None:
    results = analyse_reading(
        enrollment_script(),
        heard(
            ("thùy trái", "từ trái"),  # this physician's confusion -> proposal
            ("một phần ba giữa", "một phần ba sửa"),  # third misheard -> proposal
            ("đồng âm", "đóng âm"),  # already in the shared rules -> nothing to learn
            ("thùy phải", "thùy trái"),  # wrong side -> never learned
        ),
    )
    assert ("thùy trái", "từ trái") in by_status(results, PhraseStatus.PROPOSED)
    assert ("một phần ba giữa", "một phần ba sửa") in by_status(results, PhraseStatus.PROPOSED)
    assert ("đồng âm", "đóng âm") in by_status(results, PhraseStatus.KNOWN)
    refused = [r for r in results if r.status is PhraseStatus.REFUSED]
    assert [(r.phrase.text, r.heard, r.problem) for r in refused] == [
        ("thùy phải", "thùy trái", VariantProblem.STANDARD_PHRASE)
    ]


def test_a_phrase_asr_dropped_is_missed_not_learned() -> None:
    results = analyse_reading(enrollment_script(), heard(("bờ đa cung ", "")))
    assert by_status(results, PhraseStatus.MISSED) == [("bờ đa cung", "")]
    assert not by_status(results, PhraseStatus.PROPOSED)


# A held-out dictation that is not the enrollment script (a physician who read something else,
# skipped lines or repeated them): before the guards it gave 16 nonsense proposals such as
# "giới hạn rõ" -> "nhân năm tám" (real Zipformer output on port 8005, 2026-11-15).
OTHER_DICTATION = (
    "thùy phải kích thước mười một nhân mười một nhân năm tám ba chấm bảy thùy trái mười ba "
    "nhân mười một nhân năm mươi ba phẩy bảy nhu mô giảm âm không đồng nhất thì phải một phần "
    "ba dưới có nhân đặc đất giảm âm bờ không đều giới hạn rõ trục lớn song song bề mặt da ở "
    "bên trong không có vi vôi hóa"
)


def test_a_reading_of_something_else_proposes_nothing() -> None:
    results = analyse_reading(enrollment_script(), OTHER_DICTATION)
    assert not by_status(results, PhraseStatus.PROPOSED)
    problems = {r.problem for r in results if r.status is PhraseStatus.REFUSED}
    assert VariantProblem.READING_MISMATCH in problems
    assert VariantProblem.SOUNDS_DIFFERENT not in problems  # the reading gate decides first


def test_a_phrase_heard_as_unrelated_words_is_not_learned() -> None:
    results = analyse_reading(enrollment_script(), heard(("bờ đa cung", "phải một hai")))
    refused = [
        (r.phrase.text, r.heard, r.problem) for r in results if r.status is PhraseStatus.REFUSED
    ]
    assert refused == [("bờ đa cung", "phải một hai", VariantProblem.SOUNDS_DIFFERENT)]


def test_a_one_word_confusion_that_sounds_alike_is_proposed() -> None:
    results = analyse_reading(enrollment_script(), heard(("có nhân đặc", "có nhân đặt")))
    assert ("đặc", "đặt") in by_status(results, PhraseStatus.PROPOSED)


def test_each_nodule_is_read_in_the_physicians_lines() -> None:
    for line in enrollment_script().lines:
        assert " ".join(line.chunks).split() == line.text.split()
        assert all(len(chunk.split()) <= 12 for chunk in line.chunks)  # one breath per line
    first = enrollment_script().lines[0]
    assert first.chunks[0].startswith("thùy phải một phần ba trên có nhân đặc")
    assert "bờ không đều giới hạn rõ" in first.chunks
