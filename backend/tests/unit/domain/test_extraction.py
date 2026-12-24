import pytest

from app.domain.common.extraction_result import SegmentInput
from app.domain.tirads.dictation.extraction import extract


def run(*lines: str) -> dict[str, object]:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    return {k: v.value for k, v in result.suggestions.items()}


def test_single_nodule_dictation_yields_all_acr_features() -> None:
    v = run(
        "thùy trái 1 phần 3 giữa có nhân đặc tăng âm",
        "bờ đều giới hạn rõ",
        "trục song song",
        "bên trong có vôi hóa thô",
        "KT 11 chấm 3 nhân 10 chấm 3 nhân 9 chấm 2 0 chấm 56 tirads 4",
    )
    assert v["nodules.1.lobe"] == "left"
    assert v["nodules.1.segment"] == "middle"
    assert v["nodules.1.composition"] == "solid"
    assert v["nodules.1.echogenicity"] == "hyperechoic"
    assert v["nodules.1.margin"] == "smooth"
    assert v["nodules.1.shape"] == "wider_than_tall"
    assert v["nodules.1.echogenic_foci"] == ["macrocalcifications"]
    assert v["nodules.1.size"] == {"length_mm": 11.3, "width_mm": 10.3, "ap_mm": 9.2}
    assert v["nodules.1.physician_tirads"] == "TR4"


def test_lobe_dimensions_come_before_nodules() -> None:
    v = run("thùy phải kích thước 11 nhân 11 nhân 58 3 chấm 7", "thùy trái 13 nhân 11 nhân 50")
    assert v["gland.right_lobe"] == {"length_mm": 11, "width_mm": 11, "ap_mm": 58}
    assert v["gland.left_lobe"] == {"length_mm": 13, "width_mm": 11, "ap_mm": 50}


def test_each_location_starts_a_new_nodule() -> None:
    result = extract(
        [
            SegmentInput("a", "thùy phải 1/3 dưới có nhân đặc rất giảm âm"),
            SegmentInput("b", "thùy trái 1/3 trên có nang đường kính 2 chấm 4 tirads 1"),
        ]
    )
    v = {k: s.value for k, s in result.suggestions.items()}
    assert result.nodule_ids == [1, 2]
    assert v["nodules.2.composition"] == "cystic"
    assert v["nodules.2.size"] == {"length_mm": 2.4, "width_mm": None, "ap_mm": None}


def test_echogenic_dots_inside_a_nodule_are_foci_not_a_new_nodule() -> None:
    result = extract(
        [SegmentInput("a", "có nhân hỗn hợp chủ yếu tổ chức đặc đồng âm có nốt tăng âm lấm tấm")]
    )
    v = {k: s.value for k, s in result.suggestions.items()}
    assert result.nodule_ids == [1]
    assert v["nodules.1.composition"] == "mixed_cystic_solid"
    assert v["nodules.1.predominant"] == "solid"
    assert v["nodules.1.echogenic_foci"] == ["punctate_echogenic_foci"]


def test_later_correction_wins() -> None:
    v = run("có nhân đặc giảm âm bờ đều", "à không bờ không đều", "tirads 3 à 4")
    assert v["nodules.1.margin"] == "irregular"
    assert v["nodules.1.physician_tirads"] == "TR4"


# A size said again after a spoken self-correction replaces the size before it (manual test,
# 2026-12-02: "12.4 à không 14.2 x 11.6 x 12.8" kept 12.4).
@pytest.mark.parametrize(
    ("lines", "size"),
    [
        (
            ("có nhân đặc kích thước mười hai phẩy bốn à không mười bốn phẩy hai nhân mười một "
             "phẩy sáu nhân mười hai phẩy tám mm",),
            {"length_mm": 14.2, "width_mm": 11.6, "ap_mm": 12.8},
        ),
        (
            ("có nhân đặc kích thước mười bảy nhân tám à không kéo hết mép này là mười tám phẩy "
             "bốn nhân mười hai phẩy sáu",),
            {"length_mm": 18.4, "width_mm": 12.6, "ap_mm": None},
        ),
        (
            ("có nhân đặc mặt cắt ngang mười phẩy tám khoan nói đúng bờ ngoài là mười một phẩy "
             "hai nhân mười ba phẩy sáu",),
            {"length_mm": 11.2, "width_mm": 13.6, "ap_mm": None},
        ),
        (
            ("có nang đường kính năm mm", "à nhầm sáu mm"),
            {"length_mm": 6.0, "width_mm": None, "ap_mm": None},
        ),
    ],
)  # fmt: skip
def test_a_size_said_after_a_self_correction_replaces_it(lines, size) -> None:
    assert run(*lines)["nodules.1.size"] == size


# Controls: a later number with no correction word right before it is not the nodule's size, a
# correction of another feature does not touch the size, and a correction that gives fewer
# dimensions does not drop the ones it does not repeat.
@pytest.mark.parametrize(
    ("line", "size"),
    [
        ("có nhân đặc kích thước mười hai nhân chín mm cách bao giáp ba mm", [12.0, 9.0, None]),
        ("có nhân đặc kích thước mười hai nhân chín mm không thay đổi so với ba tháng trước",
         [12.0, 9.0, None]),
        ("có nhân đặc kích thước mười hai nhân chín bờ đều à không bờ không đều cách da ba mm",
         [12.0, 9.0, None]),
        ("có nhân đặc kích thước mười hai nhân chín nhân tám à không bảy", [12.0, 9.0, 8.0]),
    ],
)  # fmt: skip
def test_a_later_number_without_a_size_correction_keeps_the_size(line, size) -> None:
    dims = dict(zip(("length_mm", "width_mm", "ap_mm"), size, strict=True))
    assert run(line)["nodules.1.size"] == dims


def test_asr_variants_match_with_fuzzy_flag() -> None:
    result = extract(
        [SegmentInput("a", "THỦY PHẢI MỘT PHẦN BA DƯỚI CÓ NHÂN ĐẶC ĐẤT GIẢM ÂM TÂY NĂM")]
    )
    echo = result.suggestions["nodules.1.echogenicity"]
    assert echo.value == "very_hypoechoic"
    assert echo.evidence.fuzzy
    assert result.suggestions["nodules.1.physician_tirads"].value == "TR5"


def test_conclusion_is_kept_but_findings_after_it_are_extracted() -> None:
    v = run(
        "thùy trái có nhân đặc tăng âm",
        "kết luận nhân tăng âm thùy trái T4",
        "hạch nhóm 6 bên phải nghĩ tới hạch viêm phản ứng",
        "bên trong không có vi vôi hóa",
    )
    assert "nhóm VI" in str(v["impression"])
    assert v["nodules.1.echogenic_foci"] == ["none"]
    assert "nodules.2.lobe" not in v


def test_lymph_node_description_spans_its_size_line() -> None:
    v = run(
        "hạch cổ phải nhóm VI có một hạch còn quan sát rõ rốn hạch",
        "KT 8 chấm 8 nhân 5 phẩy 5",
        "hạch cổ trái không thấy hạch bệnh lý",
    )
    assert "lymph.right.status" not in v  # no impression said: the physician chooses
    assert (
        v["lymph.right.description"]
        == "nhóm VI có 1 hạch còn quan sát rõ rốn hạch, kích thước 8.8 x 5.5"
    )
    assert v["lymph.left.status"] == "normal"


def test_evidence_points_to_the_segment_and_phrase() -> None:
    result = extract([SegmentInput("seg-7", "thùy phải có nhân giảm âm", at="2026-11-04T10:00:00")])
    ev = result.suggestions["nodules.1.echogenicity"].evidence
    assert ev.segment_id == "seg-7"
    assert ev.phrase == "giảm âm"
    assert ev.at == "2026-11-04T10:00:00"
    assert result.suggestions["nodules.1.lobe"].evidence.phrase == "thùy phải"


NODULE = "có nhân đặc giảm âm kích thước mười một chấm ba nhân mười chấm ba nhân chín chấm hai"
LOBE = "thùy phải kích thước mười lăm nhân mười hai nhân bốn mươi lăm"


@pytest.mark.parametrize(
    ("line", "path", "size"),
    [
        (NODULE, "nodules.1.size", {"length_mm": 11.3, "width_mm": 10.3, "ap_mm": 9.2}),
        (LOBE, "gland.right_lobe", {"length_mm": 15.0, "width_mm": 12.0, "ap_mm": 45.0}),
    ],
)
def test_a_size_cut_anywhere_by_an_utterance_boundary_is_rejoined(line, path, size) -> None:
    words = line.split()
    # the VAD caps an utterance at 12 s, wherever that falls in the size
    for i in range(words.index("kích"), len(words)):
        first, second = " ".join(words[:i]), " ".join(words[i:])
        if first.split()[-1] in ("mười", "mươi") and second.split()[0] not in ("nhân", "chấm"):
            continue  # two bare numbers are left apart on purpose (see the next test)
        v = run(first, second)
        assert v[path] == size, first + " | " + second


def test_tens_then_a_cut_are_two_numbers() -> None:
    # "năm mươi" | "ba phẩy bảy": a size of 50 and a volume of 3.7, not 53.7
    v = run("thùy trái kích thước mười ba nhân mười một nhân năm mươi", "ba phẩy bảy")
    assert v["gland.left_lobe"] == {"length_mm": 13.0, "width_mm": 11.0, "ap_mm": 50.0}


def test_a_diameter_read_as_two_digits_is_one_tens_number() -> None:
    """Decision (owner, 2026-12-02): "đường kính hai chín phẩy bốn" is 29.4, shown approximate."""
    result = extract([SegmentInput("a", "thùy phải có nang đường kính hai chín phẩy bốn mm")])
    size = result.suggestions["nodules.1.size"]
    assert size.value == {"length_mm": 29.4, "width_mm": None, "ap_mm": None}
    assert size.evidence.fuzzy


def test_digits_split_by_a_boundary_are_rejoined() -> None:
    v = run("có nhân đặc kích thước 11.3 x 10", ".3 x 9.2")
    assert v["nodules.1.size"] == {"length_mm": 11.3, "width_mm": 10.3, "ap_mm": 9.2}


def test_dictated_lymph_conclusion_sets_that_sides_impression() -> None:
    v = run(
        "hạch cổ trái nhóm 4 có 1 hạch còn quan sát rõ rốn hạch",
        "kích thước 7 nhân 4",
        "kết luận hạch nhóm 4 bên trái nghĩ tới hạch viêm phản ứng",
    )
    assert v["lymph.left.status"] == "reactive"
    v = run("kết luận hạch nhóm 3 bên phải cần phân biệt hạch viêm và hạch bệnh lý")
    assert v["lymph.right.status"] == "indeterminate"


def test_nhan_heard_as_nam_in_sizes() -> None:
    v = run(
        "thùy phải kích thước mười lăm năm mười hai năm bốn mươi lăm",
        "thùy trái kích thước mười bốn mười một năm bốn mươi hai",
    )
    assert v["gland.right_lobe"] == {"length_mm": 15.0, "width_mm": 12.0, "ap_mm": 45.0}
    assert v["gland.left_lobe"] == {"length_mm": 14.0, "width_mm": 11.0, "ap_mm": 42.0}


def test_a_real_five_and_a_volume_are_kept() -> None:
    v = run("có nhân đặc kích thước mười một năm năm mươi tám ba chấm bảy")
    assert v["nodules.1.size"] == {"length_mm": 11.0, "width_mm": 5.0, "ap_mm": 58.0}


def test_cham_heard_as_tram_in_a_size() -> None:
    v = run("có nhân đặc kích thước tám nhân sáu trăm năm nhân bảy")
    assert v["nodules.1.size"] == {"length_mm": 8.0, "width_mm": 6.5, "ap_mm": 7.0}


def test_asr_slips_in_lobe_margin_foci_and_lymph() -> None:
    v = run(
        "thùy phái một phần ba dưới có nhân đặc rất giảm âm bò không đều bên trong có vi vô hóa",
        "tuy trái một phần ba giữa có nhân hỗn hợp bò đều không có vi mô hóa",
        "hạch cổ trái không ấy hạch bệnh lý",
    )
    assert v["nodules.1.lobe"] == "right" and v["nodules.2.lobe"] == "left"
    assert v["nodules.1.margin"] == "irregular" and v["nodules.2.margin"] == "smooth"
    assert v["nodules.1.echogenic_foci"] == ["punctate_echogenic_foci"]
    assert v["nodules.2.echogenic_foci"] == ["none"]
    assert v["lymph.left.status"] == "normal"  # "không (th)ấy hạch bệnh lý" is a negation


@pytest.mark.parametrize(
    ("line", "mm"),
    [
        ("bề dày eo bình thường", None),
        ("bề dày eo dày", None),
        ("eo tuyến mỏng", None),
        ("bề dày eo 3 mm", 3.0),
        ("eo giáp dày 5 mm", 5.0),
        ("bề dày eo tuyến giáp bình thường 4 mm", 4.0),
    ],
)
def test_isthmus_keeps_only_the_measurement(line: str, mm: float | None) -> None:
    """Department convention: no normal / thick / thin grade for the isthmus, only its mm."""
    out = run("thùy trái 13 nhân 11 nhân 50", line)
    assert not any(k.startswith("gland.isthmus") and k != "gland.isthmus_thickness_mm" for k in out)
    assert out.get("gland.isthmus_thickness_mm") == mm


def test_isthmus_without_a_number_still_places_the_next_nodule_at_the_isthmus() -> None:
    out = run("eo tuyến bình thường có nhân đặc giảm âm")
    assert out["nodules.1.lobe"] == "isthmus"


@pytest.mark.parametrize(
    "line",
    [
        "thùy phải có nhân đặc giảm âm, xâm lấn ngoài tuyến giáp",
        "thùy phải có nhân đặc giảm âm, có xâm lấn phá vỡ vỏ bao",
        "thùy phải có nhân đặc giảm âm, phá vỡ vỏ bao",
    ],
)
def test_extrathyroidal_extension_and_capsule_breach_are_one_value(line: str) -> None:
    assert run(line)["nodules.1.margin"] == "extrathyroidal_extension"


@pytest.mark.parametrize(
    ("focus", "foci"),
    [
        # department convention (ADR 0007): with or without "lấm tấm", 3 points
        ("có nốt tăng âm lấm tấm không kèm đuôi sao chổi lớn", ["punctate_echogenic_foci"]),
        ("có nốt tăng âm không kèm đuôi sao chổi lớn", ["punctate_echogenic_foci"]),
        ("có nốt tăng âm không có đuôi sao chổi", ["punctate_echogenic_foci"]),
        # a focus with a large comet tail is the artifact alone, 0 points
        ("có nốt tăng âm kèm đuôi sao chổi lớn", ["large_comet_tail"]),
        ("có nốt tăng âm lấm tấm kèm theo đuôi sao chổi lớn", ["large_comet_tail"]),
        ("nốt tăng âm có đuôi sao chổi lớn", ["large_comet_tail"]),
        ("có đuôi sao chổi lớn", ["large_comet_tail"]),
        # two foci named separately are both kept
        ("có vi vôi hóa và đuôi sao chổi lớn", ["punctate_echogenic_foci", "large_comet_tail"]),
    ],
)
def test_comet_tail_qualifies_the_echogenic_focus(focus: str, foci: list[str]) -> None:
    assert run(f"thùy phải có nhân đặc giảm âm, {focus}")["nodules.1.echogenic_foci"] == foci


def test_no_large_comet_tail_alone_sets_no_focus() -> None:
    """Physicians never say it on its own; if heard, it adds nothing and foci stay unanswered."""
    assert "nodules.1.echogenic_foci" not in run(
        "thùy phải có nhân đặc giảm âm, không kèm đuôi sao chổi lớn"
    )


# Decision (owner, 2026-12-02): in a cyst, "chấm tăng âm kèm (xảo ảnh) đuôi sao chổi (lớn)" is
# the comet-tail artifact alone: not punctate foci, and not the echogenicity of the cyst, also
# when the ASR misspells the phrase or an utterance boundary cuts it (manual test).
@pytest.mark.parametrize(
    ("lines", "fuzzy"),
    [
        (("thùy phải có nang đơn thuần trống âm hoàn toàn bên trong có vài chấm tăng âm kèm "
          "xào ảnh đuôi sao chổi lớn",), True),
        (("thùy trái có nang đơn thuần trống âm bờ đều bên trong có chấm.",
          "tăng âm kèm đuôi sao chổi lớn tirads 1"), False),
        (("thùy phải có nang đơn thuần trống âm hoàn toàn bên trong có chấn động tăng âm.",
          "kèm đuôi sao chổi lớn tirads 1"), True),
    ],
)  # fmt: skip
def test_a_comet_tail_focus_in_a_cyst_is_the_artifact_alone(lines, fuzzy) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    v = {k: s.value for k, s in result.suggestions.items()}
    assert v["nodules.1.echogenic_foci"] == ["large_comet_tail"]
    assert v["nodules.1.composition"] == "cystic"
    assert v["nodules.1.echogenicity"] == "anechoic"
    assert result.suggestions["nodules.1.echogenic_foci"].evidence.fuzzy is fuzzy


# Controls: "tăng âm" of the nodule itself stays its echogenicity, and a negated comet tail
# across a boundary leaves the focus punctate.
def test_a_nodule_echogenicity_before_a_comet_tail_is_kept() -> None:
    v = run("thùy phải có nhân đặc tăng âm.", "kèm đuôi sao chổi lớn")
    assert v["nodules.1.echogenicity"] == "hyperechoic"
    assert v["nodules.1.echogenic_foci"] == ["large_comet_tail"]
    v = run("thùy phải có nhân đặc giảm âm có nốt tăng âm lấm tấm.", "không kèm đuôi sao chổi lớn")
    assert v["nodules.1.echogenic_foci"] == ["punctate_echogenic_foci"]


@pytest.mark.parametrize(
    "line", ["bề dày eo 3 mm", "bề dày eo ba mi li mét", "bề dày eo bình thường 3 mm"]
)
def test_isthmus_size_after_be_day_eo_is_not_a_lobe_size(line: str) -> None:
    v = run("thùy trái 13 nhân 11 nhân 50", line)
    assert v["gland.isthmus_thickness_mm"] == 3.0
    assert v["gland.left_lobe"] == {"length_mm": 13, "width_mm": 11, "ap_mm": 50}


@pytest.mark.parametrize(
    "line",
    [
        "không thấy nhân",
        "hiện không thấy nốt khu trú",
        "chưa phát hiện khối bất thường",
        "không có nang",
    ],
)
def test_a_negated_nodule_opens_no_nodule(line: str) -> None:
    result = extract(
        [SegmentInput("a", "thùy phải kích thước 15 nhân 14 nhân 44"), SegmentInput("b", line)]
    )
    assert result.nodule_ids == []


def test_postop_bed_keeps_its_negated_finding() -> None:
    v = run("đã cắt toàn bộ tuyến giáp", "giường tuyến giáp hai bên không thấy khối bất thường")
    assert "nodules.1.lobe" not in v
    assert v["postop.bed"] == "hai bên không thấy khối bất thường"


def test_a_nodule_after_a_negation_is_still_read() -> None:
    v = run("không thấy hạch bệnh lý", "thùy trái có nhân đặc giảm âm")
    assert v["nodules.1.lobe"] == "left"


def test_slm_answer_stored_under_schema_1_1_still_loads() -> None:
    from app.schemas.reports import SlmRecord

    record = SlmRecord.model_validate(
        {
            "transcript_hash": "h",
            "model": "m",
            "request_version": "old",
            "finished_at": "2026-11-10T00:00:00+00:00",
            "duration_s": 1.0,
            "extraction": {
                "schema_version": "1.1",
                "gland": {"isthmus_thickness": "normal", "isthmus_thickness_mm": 3.0},
            },
        }
    )
    assert record.extraction is not None
    assert record.extraction.schema_version == "1.3"
    assert record.extraction.gland.isthmus_thickness_mm == 3.0


def test_slm_answer_stored_under_schema_1_2_loads_without_the_new_fields() -> None:
    from app.schemas.reports import SlmRecord

    record = SlmRecord.model_validate(
        {
            "transcript_hash": "h",
            "model": "m",
            "request_version": "old",
            "finished_at": "2026-12-08T00:00:00+00:00",
            "duration_s": 1.0,
            "extraction": {"schema_version": "1.2", "gland": {"isthmus_thickness_mm": 3.0}},
        }
    )
    assert record.extraction is not None
    assert record.extraction.schema_version == "1.3"
    assert record.extraction.gland.right_lobe_volume_ml is None


# A nodule word opens a new nodule only when it says so (ordinal, "khác", "thêm", "có nhân"
# after a named nodule, a second size) or after a new location; otherwise it names the nodule
# being described.
@pytest.mark.parametrize(
    "lines",
    [
        ("thùy phải 1/3 giữa giảm âm", "nốt kích thước 10 x 8 mm"),
        ("thùy phải 1/3 giữa giảm âm bờ đều", "có nhân kích thước 10 x 8 mm"),
        ("thùy phải 1/3 giữa giảm âm, nhân đặc kích thước 10 x 8 mm",),
        ("thùy trái có nhân đặc kích thước 8 x 6 mm", "nốt giảm âm bờ đều"),
        ("thùy trái có nhân đặc kích thước 8 x 6 mm", "nhân này giảm âm bờ đều"),
    ],
)  # fmt: skip
def test_nodule_word_names_the_nodule_being_described(lines: tuple[str, ...]) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.nodule_ids == [1]
    v = {k: s.value for k, s in result.suggestions.items()}
    assert "nodules.1.size" in v


@pytest.mark.parametrize(
    "lines",
    [
        ("thùy phải có nhân giảm âm kích thước 5 x 4 mm", "có nhân đặc kích thước 12 x 10 mm"),
        ("thùy phải có nhân giảm âm kích thước 5 x 4 mm", "nhân đặc kích thước 12 x 10 mm"),
        ("thùy phải 1/3 giữa giảm âm kích thước 5 x 4 mm", "một nhân khác đặc kích thước 12 mm"),
        ("thùy phải 1/3 giữa giảm âm kích thước 5 x 4 mm", "thêm 1 nốt đặc kích thước 12 mm"),
        ("thùy trái có 2 nhân", "nhân thứ nhất đặc kích thước 8 x 6 mm",
         "nhân thứ hai nang kích thước 5 x 4 mm"),
        ("thùy phải có nhân giảm âm kích thước 5 x 4 mm", "thùy trái nốt đặc kích thước 12 mm"),
    ],
)  # fmt: skip
def test_nodule_word_that_says_another_starts_one(lines: tuple[str, ...]) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.nodule_ids == [1, 2]


# Two nodules read in one utterance (the ASR gives no punctuation): the "nhân" after the first
# size is the next nodule's word, not a size separator, and the count "có hai nhân" followed by
# "nhân số 1" / "nhân thứ nhất" names the first nodule instead of leaving an empty one.
@pytest.mark.parametrize(
    "line",
    [
        "thùy trái có hai nhân nhân thứ nhất đặc giảm âm 10 nhân 8 nhân 6 nhân thứ hai nang 5 mm",
        "thùy trái có hai nhân, nhân thứ nhất đặc giảm âm 10 nhân 8 nhân 6, nhân thứ hai nang 5 mm",
        "thùy trái có hai nhân nhân số 1 đặc giảm âm 10 nhân 8 nhân 6 "
        "nhân số 2 dạng nang đường kính 5 mm",
        "thùy trái có 2 nhân nhân số một đặc giảm âm 10 nhân 8 nhân 6 nhân số hai nang 5 mm",
    ],
)
def test_two_nodules_in_one_utterance_stay_apart(line: str) -> None:
    result = extract([SegmentInput(id="s0", text=line)])
    v = {k: s.value for k, s in result.suggestions.items()}
    assert result.nodule_ids == [1, 2]
    assert v["nodules.1.lobe"] == v["nodules.2.lobe"] == "left"
    assert v["nodules.1.composition"] == "solid"
    assert v["nodules.1.echogenicity"] == "hypoechoic"
    assert v["nodules.1.size"] == {"length_mm": 10, "width_mm": 8, "ap_mm": 6}
    assert v["nodules.2.composition"] == "cystic"
    assert v["nodules.2.size"] == {"length_mm": 5, "width_mm": None, "ap_mm": None}
    assert "nodules.2.echogenicity" not in v


# Controls: "nhân" between numbers is still "x", also as the last word before a unit.
@pytest.mark.parametrize(
    ("line", "size"),
    [
        ("thùy phải có nhân đặc 12 nhân 10 nhân 8 mm", (12, 10, 8)),
        ("thùy phải có nhân đặc kích thước 12 nhân 10 mm", (12, 10, None)),
        ("thùy phải có nhân đặc 12 nhân 10 nhân 8 nhân này giảm âm", (12, 10, 8)),
    ],
)
def test_nhan_between_numbers_is_still_a_size_separator(
    line: str, size: tuple[float, float, float | None]
) -> None:
    result = extract([SegmentInput(id="s0", text=line)])
    v = {k: s.value for k, s in result.suggestions.items()}
    assert result.nodule_ids == [1]
    assert v["nodules.1.size"] == dict(zip(("length_mm", "width_mm", "ap_mm"), size, strict=True))


# "nhân số 1" said again after the next nodule was placed is not that next nodule: the features
# read for nodule 1 never land on the nodule at the lower third (wrong nodule, maybe wrong lobe).
@pytest.mark.parametrize(
    "lines",
    [
        (
            "thùy phải có hai nhân nhân số 1 ở một phần ba trên nhân số 2 ở một phần ba dưới "
            "nhân số 1 đặc giảm âm kích thước 10 nhân 8 nhân 6 mm "
            "nhân số 2 dạng nang kích thước 5 mm",
        ),
        (
            "thùy phải có hai nhân.",
            "nhân số 1 ở một phần ba trên, nhân số 2 ở một phần ba dưới.",
            "nhân số 1 đặc giảm âm kích thước 10 nhân 8 nhân 6 mm.",
            "nhân số 2 dạng nang kích thước 5 mm.",
        ),
        (
            "thùy phải một phần ba trên có một nhân.",
            "thùy trái một phần ba dưới có một nhân.",
            "nhân số 1 đặc giảm âm kích thước 10 nhân 8 nhân 6 mm.",
            "nhân số 2 dạng nang kích thước 5 mm.",
        ),
    ],
)
def test_first_ordinal_said_again_does_not_land_on_the_next_nodule(lines: tuple[str, ...]) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    v = {k: s.value for k, s in result.suggestions.items()}
    lower = [n for n in result.nodule_ids if v.get(f"nodules.{n}.segment") == "lower"]
    assert len(lower) == 1
    assert v.get(f"nodules.{lower[0]}.composition") != "solid"
    assert f"nodules.{lower[0]}.echogenicity" not in v
    assert v.get(f"nodules.{lower[0]}.size") != {"length_mm": 10, "width_mm": 8, "ap_mm": 6}
    # what was read is still in the report, for the physician to place
    assert any(v.get(f"nodules.{n}.composition") == "solid" for n in result.nodule_ids)


def test_naming_a_nodule_keeps_its_identity() -> None:
    """The nodule opened by "giảm âm" keeps its first evidence, so overrides stay attached."""
    result = extract(
        [
            SegmentInput("a", "thùy phải 1/3 giữa giảm âm"),
            SegmentInput("b", "nốt kích thước 10 x 8 mm"),
        ]
    )
    assert result.nodule_evidence[1].segment_id == "a"


# The physician says a sentence again because the ASR misheard a word of it. The repeat
# agrees with the nodule just described (same or missing values only), so the report keeps
# one nodule, completed by the repeat.
@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        # lobe misheard ("từ trái" is not a lobe variant)
        (("từ trái một phần ba giữa có nhân đặc", "thùy trái một phần ba giữa có nhân đặc"),
         {"lobe": "left", "segment": "middle", "composition": "solid"}),
        # third misheard ("sửa" for "giữa")
        (("thùy trái một phần ba sửa có nhân đặc", "thùy trái một phần ba giữa có nhân đặc"),
         {"lobe": "left", "segment": "middle", "composition": "solid"}),
        # the same sentence said twice
        (("thùy trái một phần ba giữa có nhân đặc", "thùy trái một phần ba giữa có nhân đặc"),
         {"lobe": "left", "segment": "middle", "composition": "solid"}),
        # the repeat also gives the size
        (("thùy phải một phần ba dưới có nhân đặc", "bờ đều",
          "thùy phải một phần ba dưới có nhân đặc kích thước 9 x 7 mm"),
         {"lobe": "right", "segment": "lower", "margin": "smooth",
          "size": {"length_mm": 9, "width_mm": 7, "ap_mm": None}}),
    ],
)  # fmt: skip
def test_repeating_a_misheard_sentence_keeps_one_nodule(
    lines: tuple[str, ...], expected: dict[str, object]
) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.nodule_ids == [1]
    v = {k: s.value for k, s in result.suggestions.items()}
    for key, value in expected.items():
        assert v[f"nodules.1.{key}"] == value


# Controls: a size already read, a different value, an explicit "another", or a nodule in
# between still mean another nodule.
@pytest.mark.parametrize(
    "lines",
    [
        ("thùy trái một phần ba giữa có nhân đặc kích thước 8 x 6 mm",
         "thùy trái một phần ba giữa có nhân đặc kích thước 5 x 4 mm"),
        ("từ trái một phần ba giữa có nhân đặc", "thùy trái một phần ba dưới có nhân đặc"),
        ("thùy phải một phần ba giữa có nhân đặc", "thùy trái một phần ba giữa có nhân đặc"),
        ("thùy phải một phần ba giữa có nhân đặc", "một phần ba giữa có nhân nang"),
        ("một phần ba giữa có nhân đặc", "một phần ba giữa có nhân nang"),
        ("thùy phải một phần ba giữa có nhân đặc", "thêm 1 nốt đặc"),
        ("thùy phải 1/3 giữa giảm âm kích thước 5 x 4 mm", "một nhân khác đặc kích thước 12 mm"),
    ],
)  # fmt: skip
def test_a_differing_or_explicit_next_nodule_is_another_nodule(lines: tuple[str, ...]) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.nodule_ids == [1, 2]


def test_only_the_nodule_just_described_can_be_repeated() -> None:
    lines = (
        "thùy phải một phần ba giữa có nhân đặc",
        "thùy trái một phần ba dưới có nhân nang",
        "thùy phải một phần ba giữa có nhân đặc",
    )
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.nodule_ids == [1, 2, 3]


# The physician re-reads only the misheard part ("có nhân đặc giảm âm" after "... có nhân đặc
# giảng âm"): no location of its own, so the nodule's lobe is the one carried over from the
# sentence before. It agrees with the nodule just described, so it completes that nodule.
@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (("thùy trái một phần ba giữa có nhân đặc giảng âm", "có nhân đặc giảm âm"),
         {"lobe": "left", "segment": "middle", "composition": "solid",
          "echogenicity": "hypoechoic"}),
        # several attempts in a row (owner's test on port 8005, 2026-11-15)
        (("thì phải một phần ba trên có nhân đặc rất giảm âm bờ không đều giới hạn rõ",
          "trục lớn vuông góc", "có các nốt tăng âm lấm tấm",
          "thùy trái một phần ba giữa có nhân đặc giảng âm", "có nhân đặc giảm âm",
          "nhân đặc khảm âm"),
         None),
    ],
)  # fmt: skip
def test_re_reading_part_of_a_misheard_sentence_keeps_one_nodule(
    lines: tuple[str, ...], expected: dict[str, object] | None
) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    v = {k: s.value for k, s in result.suggestions.items()}
    last = result.nodule_ids[-1]
    if expected is None:  # the attempts all complete the second nodule
        assert result.nodule_ids == [1, 2]
        assert (v["nodules.2.lobe"], v["nodules.2.echogenicity"]) == ("left", "hypoechoic")
        return
    assert result.nodule_ids == [1]
    for key, value in expected.items():
        assert v[f"nodules.{last}.{key}"] == value


# Controls for a partial re-read: a nodule that already has its size, a value that differs,
# an explicit "another", or a line in between still mean another nodule.
@pytest.mark.parametrize(
    "lines",
    [
        ("thùy trái có nhân đặc giảm âm kích thước 10 x 8 x 6 mm", "có nhân đặc giảm âm"),
        ("thùy trái một phần ba giữa có nhân đặc giảm âm", "có nhân hỗn hợp đồng âm"),
        ("thùy trái một phần ba giữa có nhân đặc giảm âm", "có nhân đặc tăng âm"),
        ("thùy trái một phần ba giữa có nhân đặc", "một nhân khác đặc giảm âm"),
        ("thùy trái một phần ba giữa có nhân đặc", "bờ đều giới hạn rõ", "trục song song",
         "kích thước 8 x 6 mm", "có nhân đặc giảm âm"),
    ],
)  # fmt: skip
def test_a_partial_line_that_differs_or_follows_a_size_is_another_nodule(
    lines: tuple[str, ...],
) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.nodule_ids == [1, 2]


# ASR spellings of "TI-RADS" seen in the benchmark transcripts (PhoWhisper-large, Zipformer-30M
# with and without hotwords); each is followed by the spoken level.
@pytest.mark.parametrize(
    "heard",
    ["tirap", "tiras", "tirace", "tigras", "tiger", "tinas", "ts", "tw", "tắt", "t", "tê đát",
     "tia rách", "tia tát", "tỷ đắt", "tuy đát", "thi đáp", "tim rách", "tim f", "iraq",
     "tri rét", "tư đáp",
     # gipformer1.5-68M on the held-out recordings (2026-11-19)
     "tidat", "tiros", "tia"],
)  # fmt: skip
def test_asr_spellings_of_tirads_give_the_dictated_level(heard: str) -> None:
    result = extract([SegmentInput("a", f"thùy phải có nhân đặc giảm âm bờ đều {heard} bốn")])
    tirads = result.suggestions["nodules.1.physician_tirads"]
    assert tirads.value == "TR4"
    assert tirads.evidence.fuzzy


def test_a_tirads_spelling_before_a_level_is_not_read_as_a_size() -> None:
    v = run("có nhân đặc giảm âm tidat bốn")
    assert v["nodules.1.physician_tirads"] == "TR4"
    assert "nodules.1.size" not in v


# Controls for "tia" next to a number: only a whole level 1-5 is a TI-RADS level; a decimal or a
# size list after it stays a size. "tia" is never dictated in the 180 reading scripts.
@pytest.mark.parametrize(
    "line", ["có nhân đặc tia 4.2 nhân 3", "có nhân đặc tia bốn chấm hai nhân ba"]
)
def test_tia_before_a_decimal_size_is_a_size(line: str) -> None:
    v = run(line)
    assert "nodules.1.physician_tirads" not in v
    assert v["nodules.1.size"] == {"length_mm": 4.2, "width_mm": 3.0, "ap_mm": None}


def test_tia_without_a_number_sets_nothing() -> None:
    assert "nodules.1.physician_tirads" not in run("có nhân đặc tia sáng")


def test_a_misheard_correction_word_keeps_the_corrected_level() -> None:
    assert run("có nhân đặc giảm âm tirap ba á bốn")["nodules.1.physician_tirads"] == "TR4"


# "KT" (kích thước) read out as "ka tê" or misheard as "tấm t": a size, never a TI-RADS level.
@pytest.mark.parametrize(
    ("line", "size"),
    [
        ("có nhân đặc ka tê bốn chấm hai nhân ba", {"length_mm": 4.2, "width_mm": 3.0}),
        ("có nhân đặc ka tê bốn nhân ba", {"length_mm": 4.0, "width_mm": 3.0}),
        ("có nhân đặc ca tê sáu chấm hai nhân năm", {"length_mm": 6.2, "width_mm": 5.0}),
        ("có nhân đặc tấm t ba chấm chín nhân hai", {"length_mm": 3.9, "width_mm": 2.0}),
    ],
)
def test_kt_heard_as_letters_is_a_size_not_a_tirads(line: str, size: dict[str, float]) -> None:
    v = run(line)
    assert "nodules.1.physician_tirads" not in v
    assert v["nodules.1.size"] == {**size, "ap_mm": None}


# "một" said on its own is the article ("một số vùng", "một hạch", "một xíu"), never a 1 mm size
# that then hides the real one (manual test, 2026-12-02).
@pytest.mark.parametrize(
    ("lines", "size"),
    [
        (
            ("thùy trái có nhân đặc đồng âm",
             "một số vùng hơi tăng âm kích thước nhân hai mươi tám phẩy năm nhân hai mươi mốt "
             "phẩy bốn nhân mười bảy phẩy hai mm"),
            {"length_mm": 28.5, "width_mm": 21.4, "ap_mm": 17.2},
        ),
        (("thùy phải có nhân đặc giảm âm", "kèm theo một hạch bên cổ phải"), None),
        (("thùy phải có nhân đặc giảm âm", "đợi một xíu nhé"), None),
        (("thùy phải có nhân đặc giảm âm", "một nhân khác ở thùy trái"), None),
    ],
)  # fmt: skip
def test_mot_alone_is_not_a_size(lines, size) -> None:
    assert run(*lines).get("nodules.1.size") == size


# Controls: with a unit or a keyword, or inside a larger number, "một" is still read.
@pytest.mark.parametrize(
    ("line", "size"),
    [
        ("có nang nhỏ đường kính một mm", {"length_mm": 1.0, "width_mm": None, "ap_mm": None}),
        ("có nang đường kính một phẩy năm", {"length_mm": 1.5, "width_mm": None, "ap_mm": None}),
        ("có nhân đặc kích thước mười một nhân chín", {"length_mm": 11.0, "width_mm": 9.0,
                                                      "ap_mm": None}),
    ],
)  # fmt: skip
def test_mot_with_a_unit_or_keyword_is_still_a_size(line, size) -> None:
    assert run(line)["nodules.1.size"] == size


# A third whose place word was lost or misheard ("một phần ba giới" for "dưới") is a place, never
# a size: its last number hid the real size (manual test, 2026-12-02).
@pytest.mark.parametrize(
    ("lines", "size"),
    [
        (("thùy trái có nang trống âm", "một phần ba giới"), None),
        (("thùy trái có nhân đặc đồng âm", "1/3 giới", "năm phẩy bốn mm"),
         {"length_mm": 5.4, "width_mm": None, "ap_mm": None}),
        (("thùy phải có nhân đặc giảm âm chiếm hai phần ba thùy",), None),
    ],
)  # fmt: skip
def test_a_third_without_its_place_word_is_not_a_size(lines, size) -> None:
    assert run(*lines).get("nodules.1.size") == size


# Controls: a third with its place word still places the nodule, and the size after it is read.
@pytest.mark.parametrize(
    ("lines", "segment", "size"),
    [
        (("thùy trái một phần ba dưới có nhân đặc giảm âm kích thước mười hai nhân tám",), "lower",
         {"length_mm": 12.0, "width_mm": 8.0, "ap_mm": None}),
        (("thùy phải có nhân đặc giảm âm", "1/3 trên", "mười hai nhân tám mm"), "upper",
         {"length_mm": 12.0, "width_mm": 8.0, "ap_mm": None}),
    ],
)  # fmt: skip
def test_a_third_with_its_place_word_still_places_the_nodule(lines, segment, size) -> None:
    v = run(*lines)
    assert v["nodules.1.segment"] == segment
    assert v["nodules.1.size"] == size


# Controls: exact spellings stay exact; the fuzzy words without a level after them, or with a
# number that cannot be a level, set nothing.
def test_exact_tirads_spellings_are_not_fuzzy() -> None:
    for line in ("có nhân đặc tirads 4", "có nhân đặc TI-RADS 4", "có nhân đặc T4"):
        result = extract([SegmentInput("a", line)])
        assert result.suggestions["nodules.1.physician_tirads"].value == "TR4"
        assert not result.suggestions["nodules.1.physician_tirads"].evidence.fuzzy


@pytest.mark.parametrize(
    "line",
    ["có nhân đặc tuy rất nhỏ", "có nhân đặc thì rất khó đánh giá", "có nhân đặc tim mạch",
     "có nhân đặc thì đã 3 năm", "có nhân đặc tuy đã 2 lần sinh thiết"],
)  # fmt: skip
def test_ordinary_words_without_a_level_set_no_tirads(line: str) -> None:
    assert "nodules.1.physician_tirads" not in run(line)


# A size cut by the VAD: the second line carries the rest of the dimensions.
@pytest.mark.parametrize(
    ("lines", "size"),
    [
        (("có nhân đặc kích thước bốn chấm bảy",
          "bốn chấm hai ba chấm tám và không chấm không bốn"),
         {"length_mm": 4.7, "width_mm": 4.2, "ap_mm": 3.8}),
        (("có nhân đặc kích thước mười ba", "chấm năm", "nhân mười một nhân chín"),
         {"length_mm": 13.5, "width_mm": 11.0, "ap_mm": 9.0}),
        (("có nhân đặc kích thước hai mươi ba chấm bảy",
          "nhưng ba mươi lăm chấm sáu nhân mười"),
         {"length_mm": 23.7, "width_mm": 35.6, "ap_mm": 10.0}),
    ],
)  # fmt: skip
def test_a_size_cut_between_dimensions_is_one_size(lines: tuple[str, ...], size) -> None:
    assert run(*lines)["nodules.1.size"] == size


def test_a_spoken_correction_between_levels_is_not_a_times() -> None:
    assert run("có nhân đặc tirads hai nhầm ba")["nodules.1.physician_tirads"] == "TR3"


@pytest.mark.parametrize("heard", ["nhưng", "ích", "ngày", "nghìn"])
def test_misheard_times_between_numbers_is_times(heard: str) -> None:
    v = run(f"có nhân đặc kích thước mười hai {heard} chín {heard} tám")
    assert v["nodules.1.size"] == {"length_mm": 12.0, "width_mm": 9.0, "ap_mm": 8.0}


def test_a_decimal_after_tirads_is_not_a_level() -> None:
    v = run("có nhân đặc kích thước mười nhân tám nhân sáu tirads 4.5")
    assert "nodules.1.physician_tirads" not in v
    assert v["nodules.1.size"] == {"length_mm": 10.0, "width_mm": 8.0, "ap_mm": 6.0}


def test_a_lobe_size_cut_between_dimensions_is_one_size() -> None:
    v = run("thùy phải kích thước mười lăm mười sáu", "ba tám bốn chấm hai")
    assert v["gland.right_lobe"] == {"length_mm": 15.0, "width_mm": 16.0, "ap_mm": 38.0}


def test_a_new_nodule_after_a_size_is_not_joined_to_it() -> None:
    v = run("có nhân đặc kích thước mười hai nhân chín", "hai nhân đặc khác ở thùy trái")
    assert v["nodules.1.size"] == {"length_mm": 12.0, "width_mm": 9.0, "ap_mm": None}


# A size read through a guess is shown as approximate; a size dictated plainly is not.
@pytest.mark.parametrize(
    ("lines", "approx"),
    [
        (("có nhân đặc kích thước mười hai ích chín ích tám",), True),
        (("có nhân đặc kích thước chín hờ chấm hai nhân sáu",), True),
        (("có nhân đặc kích thước mười lăm điểm chín nhân mười",), True),
        (("có nhân đặc kích thước hai chín chấm bốn nhân mười một nhân chín",), True),
        (("có nhân đặc kích thước bốn chấm bảy", "bốn chấm hai ba chấm tám"), True),
        (("có nhân đặc kích thước mười hai nhân chín nhân tám",), False),
        (("có nhân đặc kích thước ba hai chấm tám hai chấm chín",), False),
        (("có nhân đặc kích thước mười một", "chấm ba nhân mười"), False),
    ],
)
def test_a_guessed_size_is_marked_approximate(lines: tuple[str, ...], approx: bool) -> None:
    result = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)])
    assert result.suggestions["nodules.1.size"].evidence.fuzzy is approx


# A real reading (2026-11-20): the right-lobe nodule is TR4 (solid 2, hypoechoic 2, coarse
# calcification 1), not TR5 from a negated capsule break and a phantom calcification nodule.
@pytest.mark.parametrize(
    "line",
    [
        "có nhân đặc giảm âm bờ rõ đều chưa thấy phá vỡ vỏ bao",
        "có nhân đặc giảm âm bờ rõ đều không thấy phá vỡ vỏ bao",
        "có nhân đặc giảm âm bờ rõ đều không có dấu hiệu xâm lấn vỏ bao",
    ],
)
def test_a_negated_capsule_break_is_not_extrathyroidal_extension(line: str) -> None:
    assert run(line)["nodules.1.margin"] == "smooth"


def test_a_stated_capsule_break_is_still_extrathyroidal_extension() -> None:
    assert run("có nhân đặc giảm âm phá vỡ vỏ bao")["nodules.1.margin"] == (
        "extrathyroidal_extension"
    )


@pytest.mark.parametrize(
    ("line", "shape"),
    [
        ("có nhân đặc chiều cao nhỏ hơn chiều rộng", "wider_than_tall"),
        ("có nhân đặc tỷ lệ d trên r nhỏ hơn một", "wider_than_tall"),
        ("có nhân đặc tỷ lệ d trên r lớn hơn một", "taller_than_wide"),
        ("có nhân đặc không cao hơn rộng", None),
    ],
)
def test_shape_from_height_and_width(line: str, shape: str | None) -> None:
    assert run(line).get("nodules.1.shape") == shape


# Manual test 2026-12-02 (script K04): "không thấy vôi hóa hay nốt tăng âm bên trong" negates the
# whole list, so the nodule has no echogenic focus (TR3), not "none" plus punctate foci (+3, TR4).
@pytest.mark.parametrize(
    "line",
    [
        "có nhân đặc đồng âm bờ đều không thấy vôi hóa hay nốt tăng âm bên trong",
        "có nhân đặc đồng âm bờ đều không có vi vôi hóa hoặc nốt tăng âm",
        "có nhân đặc đồng âm bờ đều không thấy nốt tăng âm hay vôi hóa",
        "có nhân đặc đồng âm bờ đều không thấy phôi hóa hay nốt tăng âm bên trong",  # gipformer
    ],
)
def test_a_negation_covers_the_whole_list_of_foci(line: str) -> None:
    assert run(line)["nodules.1.echogenic_foci"] == ["none"]


@pytest.mark.parametrize(
    ("line", "foci"),
    [
        ("có nhân đặc đồng âm không thấy vôi hóa", ["none"]),
        ("có nhân đặc đồng âm có nốt tăng âm lấm tấm", ["punctate_echogenic_foci"]),
        (
            "có nhân đặc đồng âm có vôi hóa thô và nốt tăng âm lấm tấm",
            ["macrocalcifications", "punctate_echogenic_foci"],
        ),
        ("có nhân đặc đồng âm có nốt tăng âm không kèm đuôi sao chổi", ["punctate_echogenic_foci"]),
    ],
)
def test_foci_outside_a_negated_list_read_as_before(line: str, foci: list[str]) -> None:
    assert run(line)["nodules.1.echogenic_foci"] == foci


@pytest.mark.parametrize("word", ["vôi hóa", "phôi hóa"])
def test_a_calcification_dot_belongs_to_the_nodule(word: str) -> None:
    result = extract(
        [
            SegmentInput("a", "thùy phải có một nhân đặc giảm âm kích thước 12 nhân 10 nhân 14 mm"),
            SegmentInput("b", f"bên trong không có vi vôi hóa có một nốt {word} thô 1.2 mm"),
            SegmentInput("c", "phân loại tirads 4"),
        ]
    )
    v = {k: s.value for k, s in result.suggestions.items()}
    assert result.nodule_ids == [1]
    assert v["nodules.1.echogenic_foci"] == ["macrocalcifications"]
    assert v["nodules.1.size"] == {"length_mm": 12.0, "width_mm": 10.0, "ap_mm": 14.0}
    assert v["nodules.1.physician_tirads"] == "TR4"


def test_lymph_node_findings_stay_out_of_the_last_nodule() -> None:
    v = run(
        "thùy trái cực dưới có nang dạng bọt biển có đuôi sao chổi",
        "hạch cổ hai bên dạng bầu dục tưới máu rốn hạch bình thường không thấy vi vôi hóa",
    )
    assert v["nodules.1.echogenic_foci"] == ["large_comet_tail"]
