"""A finding the dictation denies does not enter a TI-RADS draft as present."""

import pytest

from app.domain.common.extraction_result import SegmentInput
from app.domain.tirads.dictation.denial import denied_words, refuted
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.dictation.slm_merge import SlmSource, merge_slm
from app.schemas.extraction import (
    CompositionField,
    EchogenicFociField,
    Location,
    MarginField,
    Nodule,
    NoduleSize,
    ShapeField,
    TiradsExtraction,
)

SRC = SlmSource(model="fake", segment_id="s0")
HEAD = "thùy phải 1/3 giữa có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9"
PUNCTATE, MACRO, RIM = "punctate_echogenic_foci", "macrocalcifications", "peripheral_calcifications"


def merged(line: str, **features):
    """The draft of one nodule described by ``line``, with this LLM answer as sole source."""
    nodule = Nodule(
        nodule_id=1,
        location=Location(lobe="right"),
        size=NoduleSize(length_mm=12, width_mm=11, ap_mm=9),
        composition=CompositionField(value="solid"),
        **features,
    )
    lines = [HEAD, line]
    rules = extract([SegmentInput(f"s{i}", t) for i, t in enumerate(lines)])
    answer = TiradsExtraction(nodules=[nodule])
    return merge_slm(rules, answer, SRC, sole=True, denials=denied_words(lines))[0]


def foci(*values: str) -> dict:
    return {"echogenic_foci": EchogenicFociField(value=list(values))}


@pytest.mark.parametrize(
    ("line", "read", "kept", "withheld"),
    [
        # the case of the handover: TR5 shown instead of TR4
        ("không có vi vôi hóa", [PUNCTATE], None, [PUNCTATE]),
        ("bên trong không vôi hóa", [PUNCTATE], None, [PUNCTATE]),
        ("bên trong không vôi hóa", [MACRO, RIM], None, [MACRO, RIM]),
        ("không thấy vôi hóa hay nốt tăng âm bên trong", [MACRO], None, [MACRO]),
        # "no micro-calcification" says nothing of the other kinds
        ("không có vi vôi hóa", [MACRO], [MACRO], None),
        ("không có vi vôi hóa", [PUNCTATE, MACRO], [MACRO], [PUNCTATE]),
        # said, or agreed to be absent
        ("không có vi vôi hóa", ["none"], ["none"], None),
        ("có nốt tăng âm lấm tấm", [PUNCTATE], [PUNCTATE], None),
        ("có nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn", [PUNCTATE], [PUNCTATE], None),
        ("có vôi hóa thô không có vi vôi hóa", [MACRO], [MACRO], None),
        # never mentioned: nothing denies it
        ("bờ không đều", [PUNCTATE], [PUNCTATE], None),
    ],
)
def test_a_denied_focus_is_left_out(line, read, kept, withheld) -> None:
    result = merged(line, **foci(*read))
    path = "nodules.1.echogenic_foci"
    got = result.suggestions.get(path)
    assert (got.value if got else None) == kept
    held = result.denied.get(path)
    assert (held.value if held else None) == withheld


def test_the_reminder_can_quote_the_words_and_the_rules_fill_nothing() -> None:
    result = merged("không có vi vôi hóa", **foci(PUNCTATE))
    held = result.denied["nodules.1.echogenic_foci"]
    assert held.evidence.quote == "không có vi vôi hóa"
    assert held.evidence.source == "slm"
    assert "nodules.1.echogenic_foci" not in result.suggestions  # not the rules' "none"


@pytest.mark.parametrize(
    "line",
    ["không thấy phá vỡ vỏ bao", "chưa thấy dấu hiệu xâm lấn bao giáp", "không xâm lấn vỏ bao"],
)
def test_a_denied_capsule_break_is_left_out(line: str) -> None:
    result = merged(line, margin=MarginField(value="extrathyroidal_extension"))
    assert "nodules.1.margin" not in result.suggestions
    assert result.denied["nodules.1.margin"].evidence.quote == line


def test_a_denied_vertical_shape_is_left_out() -> None:
    result = merged("không cao hơn rộng", shape=ShapeField(value="taller_than_wide"))
    assert "nodules.1.shape" not in result.suggestions
    assert result.denied["nodules.1.shape"].value == "taller_than_wide"


@pytest.mark.parametrize(
    ("line", "feature", "value"),
    [
        # the negation is part of the finding's name
        ("bờ không đều", "margin", "irregular"),
        ("bờ không rõ", "margin", "ill_defined"),
        ("nhu mô không đồng nhất bờ không đều", "margin", "irregular"),
        # denied of one nodule, said of another: which is meant cannot be told from the words
        ("phá vỡ vỏ bao, nhân khác không phá vỡ vỏ bao", "margin", "extrathyroidal_extension"),
        ("xâm lấn cơ trước giáp, không phá vỡ vỏ bao", "margin", "extrathyroidal_extension"),
        ("trục vuông góc, nhân khác không cao hơn rộng", "shape", "taller_than_wide"),
        ("tỷ lệ D trên R lớn hơn 1, nhân khác không cao hơn rộng", "shape", "taller_than_wide"),
        # the denial is of another feature
        ("không cao hơn rộng", "margin", "extrathyroidal_extension"),
    ],
)
def test_a_finding_that_was_said_is_kept(line: str, feature: str, value: str) -> None:
    answer = {"margin": MarginField, "shape": ShapeField}[feature](value=value)
    result = merged(line, **{feature: answer})
    assert result.suggestions[f"nodules.1.{feature}"].value == value
    assert not result.denied


def test_a_withheld_value_is_not_counted_as_filled() -> None:
    lines = [HEAD, "không có vi vôi hóa"]
    rules = extract([SegmentInput(f"s{i}", t) for i, t in enumerate(lines)])

    def filled(*values: str) -> int:
        nodule = Nodule(nodule_id=1, composition=CompositionField(value="solid"), **foci(*values))
        return merge_slm(rules, TiradsExtraction(nodules=[nodule]), SRC, sole=True)[1]

    assert filled(PUNCTATE) == filled("none") - 1


def test_a_vague_calcification_is_refuted_only_by_a_plain_denial() -> None:
    def rule(line: str):
        lines = [HEAD, line]
        found = extract([SegmentInput(f"s{i}", t) for i, t in enumerate(lines)])
        return found.suggestions["nodules.1.echogenic_foci"]

    assert refuted("nodule.foci_unspecified", True, rule("không vôi hóa"), {})
    assert not refuted("nodule.foci_unspecified", True, rule("không có vi vôi hóa"), {})


# SYN-130 as one speech engine wrote it: a nodule the LLM read was paired with its neighbour,
# whose "không vôi hóa" then took a right coarse calcification away.
@pytest.mark.parametrize(("size", "kept"), [((7.8, 5.9, 6), True), ((9, 12, 11), False)])
def test_only_the_same_nodule_can_refute_a_focus(size, kept) -> None:
    line = "thùy phải 1/3 giữa có nhân đặc giảm âm không vôi hóa kích thước "
    line += "6.7 nhân 4.5 nhân 7.4" if kept else "12 nhân 11 nhân 9"
    length, width, ap = size
    nodule = Nodule(
        nodule_id=1,
        location=Location(lobe="right"),
        size=NoduleSize(length_mm=length, width_mm=width, ap_mm=ap),
        **foci(MACRO),
    )
    answer = TiradsExtraction(nodules=[nodule])
    result = merge_slm(extract([SegmentInput("s0", line)]), answer, SRC, sole=True)[0]
    assert ("nodules.1.echogenic_foci" in result.suggestions) is kept


@pytest.mark.parametrize(
    ("second_size", "answer_size"),
    [
        ("8 nhân 7 nhân 6", NoduleSize()),
        ("12 nhân 11 nhân 9", NoduleSize(length_mm=12, width_mm=11, ap_mm=9)),
    ],
)
def test_an_ambiguous_pair_cannot_delete_a_neighbours_calcification(
    second_size: str, answer_size: NoduleSize
) -> None:
    source = [
        HEAD + " không vôi hóa",
        f"thùy phải 1/3 giữa có nhân đặc giảm âm kích thước {second_size} có vôi hóa thô",
    ]
    rules = extract([SegmentInput(f"s{i}", text) for i, text in enumerate(source)])
    model = Nodule(
        nodule_id=1,
        location=Location(lobe="right"),
        size=answer_size,
        **foci(MACRO),
    )
    result = merge_slm(rules, TiradsExtraction(nodules=[model]), SRC, sole=True)[0]
    found = result.suggestions.get("nodules.1.echogenic_foci")
    assert found is not None and found.value == [MACRO]
