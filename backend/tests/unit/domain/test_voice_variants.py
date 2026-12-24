"""Physician voice-profile variants: extra lexicon rules for one physician's ASR confusions."""

import pytest

from app.domain.common.extraction_result import SegmentInput
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.dictation.voice import (
    VariantProblem,
    VoiceVariantSpec,
    check_variant,
    compile_variants,
)


def run(text: str, *variants: VoiceVariantSpec) -> dict:
    result = extract([SegmentInput(id="s1", text=text)], compile_variants(variants))
    return result.suggestions


LEFT_AS_TU = VoiceVariantSpec("nodule.lobe", "left", "từ trái")


def test_profile_variant_fills_the_lobe_heard_with_this_physicians_accent() -> None:
    plain = run("từ trái có nhân đặc giảm âm")
    assert "nodules.1.lobe" not in plain
    found = run("từ trái có nhân đặc giảm âm", LEFT_AS_TU)
    assert found["nodules.1.lobe"].value == "left"
    assert found["nodules.1.lobe"].evidence.fuzzy  # shown as an approximate match
    assert found["nodules.1.lobe"].evidence.rule.startswith("voice:")


def test_profile_variant_with_numbers_fills_the_third() -> None:
    variant = VoiceVariantSpec("nodule.segment", "middle", "một phần ba sửa")
    assert check_variant(variant) is None
    found = run("thùy phải một phần ba sửa có nhân đặc giảm âm", variant)
    assert found["nodules.1.segment"].value == "middle"
    assert found["nodules.1.lobe"].value == "right"


def test_standard_dictation_is_unchanged_by_a_profile() -> None:
    text = "thùy phải 1/3 dưới có nhân đặc giảm âm bờ đều"
    assert {k: v.value for k, v in run(text).items()} == {
        k: v.value for k, v in run(text, LEFT_AS_TU).items()
    }


@pytest.mark.parametrize(
    ("spec", "problem"),
    [
        # a standard phrase already means something: a profile never redefines it
        (VoiceVariantSpec("nodule.lobe", "right", "thùy trái"), VariantProblem.STANDARD_PHRASE),
        (VoiceVariantSpec("nodule.lobe", "left", "thùy trái"), VariantProblem.STANDARD_PHRASE),
        (
            VoiceVariantSpec("nodule.echogenicity", "hyperechoic", "giảm âm"),
            VariantProblem.STANDARD_PHRASE,
        ),
        # a variant fixes the word for the lobe, never the side
        (VoiceVariantSpec("nodule.lobe", "left", "từ phải"), VariantProblem.SIDE_MISMATCH),
        (VoiceVariantSpec("nodule.lobe", "left", "từ"), VariantProblem.SIDE_MISMATCH),
        # only closed-value nodule features; never sizes, negations or the stated TI-RADS
        (VoiceVariantSpec("nodule.size", "1", "một nhân"), VariantProblem.FIELD_NOT_ALLOWED),
        (
            VoiceVariantSpec("gland.echotexture", "hypo_heterogeneous", "nhu mô"),
            VariantProblem.FIELD_NOT_ALLOWED,
        ),
        (VoiceVariantSpec("nodule.lobe", "middle", "từ trái"), VariantProblem.UNKNOWN_VALUE),
        (VoiceVariantSpec("nodule.segment", "middle", "1 3"), VariantProblem.NO_WORDS),
        (VoiceVariantSpec("nodule.segment", "middle", "  "), VariantProblem.NO_WORDS),
    ],
)
def test_unsafe_variants_are_refused(spec: VoiceVariantSpec, problem: VariantProblem) -> None:
    assert check_variant(spec) is problem


def test_accepted_variants_pass_the_check() -> None:
    assert check_variant(LEFT_AS_TU) is None
    assert check_variant(VoiceVariantSpec("nodule.lobe", "left", "chú trái")) is None
