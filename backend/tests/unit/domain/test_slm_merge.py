from app.domain.common.extraction_result import SegmentInput
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.dictation.slm_merge import SlmSource, merge_slm
from app.schemas.extraction import (
    CompositionField,
    EchogenicFociField,
    EchogenicityField,
    Gland,
    LobeSize,
    Location,
    LymphNodes,
    LymphSide,
    MarginField,
    Nodule,
    NoduleSize,
    PhysicianTiradsField,
    ShapeField,
    TiradsExtraction,
)

SRC = SlmSource(model="fake", segment_id="s0")


def rules(*lines: str):
    return extract([SegmentInput(f"s{i}", t) for i, t in enumerate(lines)])


def nodule(nid: int, lobe: str, dims: tuple[float, float, float], **fields) -> Nodule:
    return Nodule(
        nodule_id=nid,
        location=Location(lobe=lobe),
        size=NoduleSize(length_mm=dims[0], width_mm=dims[1], ap_mm=dims[2]),
        **fields,
    )


ONE_NODULE = "thùy phải 1/3 giữa có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9"


def contradicting_answer() -> TiradsExtraction:
    return TiradsExtraction(
        nodules=[
            nodule(
                1,
                "right",
                (12, 11, 9),
                composition=CompositionField(value="cystic"),  # contradicts the rules
                margin=MarginField(value="irregular"),
                echogenic_foci=EchogenicFociField(value=["macrocalcifications"]),
            )
        ]
    )


# The SLM's reading of a nodule wins, its size and features included, except margin, shape and
# echogenic foci (below). Decision, owner, 2026-12-02: on the 16 re-recorded manual-test cases
# (PhoWhisper) the rules' features and sizes kept 2 fields right that the SLM read wrong, and
# turned 10 right ones wrong (eval/results/2026-12-02-slm-wins-merge.md).
def test_the_slm_reading_wins_and_the_rules_fill_what_it_left_empty() -> None:
    r = rules(ONE_NODULE)
    merged, filled = merge_slm(r, contradicting_answer(), SRC)
    s = merged.suggestions
    assert s["nodules.1.composition"].value == "cystic"
    assert s["nodules.1.composition"].evidence.source == "slm"
    assert s["nodules.1.margin"].value == "irregular"
    assert s["nodules.1.margin"].evidence.source == "slm"
    # a value both read keeps the rules' evidence, which quotes the words heard
    assert s["nodules.1.size"].evidence.source == "rules"
    # the SLM left echogenicity empty: the rules fill it
    assert s["nodules.1.echogenicity"].value == "hypoechoic"
    assert s["nodules.1.echogenicity"].evidence.source == "rules"
    assert filled == 5  # lobe, size, composition, margin, foci
    assert merged.nodule_ids == [1]
    # the nodule keeps the rules' identity, so a physician's choice on it stays with it
    assert merged.nodule_anchors == r.nodule_anchors


# Margin and shape keep the rules' reading when both read one (decision, owner, 2026-12-02): the
# SLM misses negations the rules know ("không thấy phá vỡ vỏ bao", "không cao hơn rộng"), and with
# them the level of the physician-read case PHYS-001. The SLM's reading stays beside it to choose.
def test_margin_and_shape_keep_the_rules_reading() -> None:
    r = rules(
        "thùy phải 1/3 giữa có nhân đặc giảm âm bờ đều chiều cao nhỏ hơn chiều rộng "
        "kích thước 12 nhân 11 nhân 9"
    )
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (12, 11, 9),
                   composition=CompositionField(value="cystic"),
                   margin=MarginField(value="extrathyroidal_extension"),
                   shape=ShapeField(value="taller_than_wide")),
        ]
    )  # fmt: skip
    s = merge_slm(r, slm, SRC)[0].suggestions
    assert s["nodules.1.margin"].value == "smooth"
    assert s["nodules.1.margin"].evidence.source == "rules"
    assert s["nodules.1.margin"].alternative == "extrathyroidal_extension"
    assert s["nodules.1.shape"].value == "wider_than_tall"
    assert s["nodules.1.shape"].alternative == "taller_than_wide"
    # every other feature still takes the SLM's reading
    assert s["nodules.1.composition"].value == "cystic"
    assert s["nodules.1.composition"].alternative == "solid"


# The SLM finds a focus inside a negated list ("không thấy vôi hóa hay nốt tăng âm") or in the
# neighbouring nodule; letting it win the foci cost 4-5 nodules on each eval set for 1 gained on the
# manual-test recordings (eval/results/2026-12-02-slm-wins-merge.md).
def test_echogenic_foci_keep_the_rules_reading() -> None:
    r = rules(
        "thùy phải 1/3 giữa có nhân đặc đồng âm bờ đều "
        "không thấy vôi hóa hay nốt tăng âm bên trong kích thước 12 nhân 11 nhân 9"
    )
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (12, 11, 9),
                   echogenic_foci=EchogenicFociField(value=["punctate_echogenic_foci"])),
        ]
    )  # fmt: skip
    s = merge_slm(r, slm, SRC)[0].suggestions
    assert s["nodules.1.echogenic_foci"].value == ["none"]
    assert s["nodules.1.echogenic_foci"].evidence.source == "rules"
    assert s["nodules.1.echogenic_foci"].alternative == ["punctate_echogenic_foci"]


def test_gaps_only_mode_never_replaces_a_rule_value() -> None:
    r = rules(ONE_NODULE)
    merged, filled = merge_slm(r, contradicting_answer(), SRC, slm_first=False)
    s = merged.suggestions
    assert s["nodules.1.composition"].value == "solid"  # rule value kept
    assert s["nodules.1.composition"].evidence.source == "rules"
    assert s["nodules.1.margin"].value == "irregular"
    assert s["nodules.1.margin"].evidence.source == "slm"
    assert s["nodules.1.echogenic_foci"].value == ["macrocalcifications"]
    assert filled == 2
    assert merged.nodule_ids == [1]


def test_slm_adds_a_nodule_the_rules_missed() -> None:
    r = rules("thùy phải 1/3 giữa có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9")
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (12, 11, 9)),
            nodule(2, "left", (5, 4, 4), margin=MarginField(value="smooth")),
        ]
    )
    merged, _ = merge_slm(r, slm, SRC)
    assert merged.nodule_ids == [1, 2]
    assert merged.suggestions["nodules.2.lobe"].value == "left"
    assert merged.suggestions["nodules.2.margin"].evidence.source == "slm"


def test_same_count_with_a_misread_size_pairs_in_order_without_duplicates() -> None:
    r = rules("thùy phải có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9")
    slm = TiradsExtraction(
        nodules=[nodule(1, "right", (21, 11, 9), margin=MarginField(value="lobulated"))]
    )
    merged, _ = merge_slm(r, slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.nodule_anchors == r.nodule_anchors
    size = merged.suggestions["nodules.1.size"]
    # the SLM's size is shown; the size the rules read stays beside it, for the physician to pick
    assert size.value == {"length_mm": 21, "width_mm": 11, "ap_mm": 9}
    assert size.evidence.source == "slm"
    assert size.alternative == {"length_mm": 12, "width_mm": 11, "ap_mm": 9}
    assert merged.suggestions["nodules.1.margin"].value == "lobulated"
    kept, _ = merge_slm(r, slm, SRC, slm_first=False)
    assert kept.suggestions["nodules.1.size"].evidence.source == "rules"


def test_the_slm_nodule_count_wins() -> None:
    r = rules(
        "thùy phải có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9",
        "thùy trái có nhân đặc đồng âm kích thước 5 nhân 4 nhân 4",
    )
    slm = TiradsExtraction(
        nodules=[nodule(1, "isthmus", (30, 30, 30), composition=CompositionField(value="cystic"))]
    )
    merged, _ = merge_slm(r, slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["nodules.1.lobe"].value == "isthmus"
    assert not [p for p in merged.suggestions if p.startswith("nodules.2.")]
    # filling gaps only, the SLM never removes or adds nodules when it reads fewer
    kept, _ = merge_slm(r, slm, SRC, slm_first=False)
    assert kept.nodule_ids == [1, 2]


# The SLM only adds what the rules missed, and an added nodule must be a finding the physician
# dictated. Seen on gipformer transcripts (held-out, 2026-11-19): the lobe volume after a lobe
# size ("thùy phải 11 nhân 17 nhân 6, 5.9") read as a right-lobe nodule with no finding, a
# "nodule" carrying the lobe's own measurements, and the same lesion listed twice.
LEFT_NODULE = "thùy trái 1/3 giữa có nhân đặc giảm âm kích thước 25 nhân 17 nhân 26"


def test_an_slm_item_with_no_finding_is_not_added_as_a_nodule() -> None:
    slm = TiradsExtraction(
        nodules=[
            Nodule(nodule_id=1, location=Location(lobe="right"),
                   size=NoduleSize(length_mm=5.9, width_mm=4.9)),
            nodule(2, "left", (25, 17, 26), composition=CompositionField(value="solid")),
        ]
    )  # fmt: skip
    merged, _ = merge_slm(rules(LEFT_NODULE), slm, SRC)
    assert merged.nodule_ids == [1]


def test_an_slm_nodule_measured_like_its_lobe_is_not_added() -> None:
    slm = TiradsExtraction(
        gland=Gland(right_lobe=LobeSize(length_mm=54, width_mm=13, ap_mm=18)),
        nodules=[
            nodule(1, "right", (6.6, 13, 18), composition=CompositionField(value="cystic")),
            nodule(2, "left", (25, 17, 26), composition=CompositionField(value="solid")),
        ],
    )
    merged, _ = merge_slm(rules(LEFT_NODULE), slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["gland.right_lobe"].evidence.source == "slm"  # the lobe still fills


def test_the_same_lesion_listed_twice_by_the_slm_is_added_once() -> None:
    twin = {"composition": CompositionField(value="solid")}
    slm = TiradsExtraction(
        nodules=[nodule(1, "right", (7, 6, 5), **twin), nodule(2, "right", (7, 6, 5), **twin)]
    )
    merged, _ = merge_slm(rules("nhu mô giảm âm không đồng nhất"), slm, SRC)
    assert merged.nodule_ids == [1]


# Two real nodules can share a lobe and a size; place and findings tell them apart.
def test_two_nodules_in_one_lobe_with_the_same_size_are_both_added() -> None:
    slm = TiradsExtraction(
        nodules=[
            Nodule(nodule_id=1, location=Location(lobe="right", segment="upper"),
                   size=NoduleSize(length_mm=7, width_mm=6, ap_mm=5),
                   composition=CompositionField(value="solid")),
            Nodule(nodule_id=2, location=Location(lobe="right", segment="lower"),
                   size=NoduleSize(length_mm=7, width_mm=6, ap_mm=5),
                   composition=CompositionField(value="cystic")),
        ]
    )  # fmt: skip
    merged, _ = merge_slm(rules("nhu mô giảm âm không đồng nhất"), slm, SRC)
    assert merged.nodule_ids == [1, 2]
    assert merged.suggestions["nodules.2.segment"].value == "lower"


def test_an_item_that_is_not_added_does_not_hide_a_valid_one() -> None:
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (7, 6, 5)),  # no finding: not a nodule to add
            nodule(2, "right", (7, 6, 5), composition=CompositionField(value="solid")),
        ]
    )
    merged, _ = merge_slm(rules("nhu mô giảm âm không đồng nhất"), slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["nodules.1.composition"].value == "solid"


# Control: a real nodule may by chance share two measurements with its lobe; its place in the
# lobe and its dictated level show it is a nodule, not the lobe size.
def test_a_placed_nodule_sharing_two_sizes_with_its_lobe_is_added() -> None:
    slm = TiradsExtraction(
        gland=Gland(right_lobe=LobeSize(length_mm=54, width_mm=13, ap_mm=18)),
        nodules=[
            Nodule(nodule_id=1, location=Location(lobe="right", segment="lower"),
                   size=NoduleSize(length_mm=10, width_mm=13, ap_mm=18),
                   composition=CompositionField(value="solid"),
                   physician_tirads=PhysicianTiradsField(value="TR4")),
        ],
    )  # fmt: skip
    merged, _ = merge_slm(rules("nhu mô giảm âm không đồng nhất"), slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["nodules.1.physician_tirads"].value == "TR4"


# SYN-128 (held-out, gipformer): the SLM read the right lobe's size line, "21 x 10 x 43, volume
# 4.7", as a solid right-lobe nodule of 4.7 x 10 x 3.9 with no third and no level. Nothing in
# the dictation describes a right-lobe nodule. The lobe's volume counts as one of its numbers.
SYN_128 = [
    "thùy phải 21 nhân 10 nhân 43 4.7 thùy trái kích thước 12 nhân 10 nhân 54 3.4",
    "thùy trái 1/3 dưới có nhân hỗn hợp chủ yếu tổ chức đặc giảm âm bờ đều "
    "kích thước 13.6 nhân 10.1 nhân 14.8 tirads 4",
]


def test_a_lobe_size_and_volume_read_as_an_unplaced_nodule_is_not_added() -> None:
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (4.7, 10, 3.9), composition=CompositionField(value="solid")),
            Nodule(nodule_id=2, location=Location(lobe="left", segment="lower"),
                   size=NoduleSize(length_mm=14.8, width_mm=13.6, ap_mm=10.1),
                   composition=CompositionField(value="mixed_cystic_solid"),
                   physician_tirads=PhysicianTiradsField(value="TR4")),
        ]
    )  # fmt: skip
    merged, _ = merge_slm(rules(*SYN_128), slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["nodules.1.lobe"].value == "left"
    gaps_only, _ = merge_slm(rules(*SYN_128), slm, SRC, slm_first=False)
    assert gaps_only.nodule_ids == [1]


# Controls: a nodule the physician did dictate, without a third, that the rules missed (words
# misheard), is still added; one of its sizes may equal a lobe number by chance.
LOBE_LINE = "thùy phải 45 nhân 15 nhân 14 5.2"


def test_an_unplaced_nodule_with_its_own_size_is_added() -> None:
    slm = TiradsExtraction(
        nodules=[nodule(1, "right", (6, 5, 4), composition=CompositionField(value="solid"))]
    )
    merged, _ = merge_slm(rules(LOBE_LINE), slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["nodules.1.size"].value == {"length_mm": 6, "width_mm": 5, "ap_mm": 4}


def test_an_unplaced_nodule_sharing_one_number_with_its_lobe_is_added() -> None:
    slm = TiradsExtraction(
        nodules=[nodule(1, "right", (5.2, 4, 3), composition=CompositionField(value="cystic"))]
    )
    merged, _ = merge_slm(rules(LOBE_LINE), slm, SRC)
    assert merged.nodule_ids == [1]


# Control: nodules with findings that the rules missed are still added, one per lesion.
def test_slm_adds_every_distinct_nodule_with_a_finding_when_the_rules_read_none() -> None:
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (1.9, 1.5, 1.2), composition=CompositionField(value="cystic")),
            nodule(2, "left", (8, 6, 5), composition=CompositionField(value="solid")),
        ]
    )
    merged, _ = merge_slm(rules("nhu mô giảm âm không đồng nhất"), slm, SRC)
    assert merged.nodule_ids == [1, 2]


def test_gland_and_lymph_gaps_are_filled() -> None:
    r = rules("thùy phải có nhân đặc giảm âm")
    slm = TiradsExtraction(
        gland=Gland(right_lobe=LobeSize(length_mm=45, width_mm=15, ap_mm=14)),
        lymph_nodes=LymphNodes(right=LymphSide(impression="suspicious")),
    )
    merged, filled = merge_slm(r, slm, SRC)
    assert merged.suggestions["gland.right_lobe"].value == {
        "length_mm": 45,
        "width_mm": 15,
        "ap_mm": 14,
    }
    assert merged.suggestions["lymph.right.status"].value == "suspicious"
    assert filled == 2


def test_a_feature_read_differently_is_kept_with_the_other_reading() -> None:
    from app.domain.common.fields import merge
    from app.domain.tirads.fields import TIRADS_REGISTRY
    from app.domain.tirads.validation import disagreement_issues
    from app.messages.tirads import OPTION_LABELS

    r = rules(ONE_NODULE)
    merged, _ = merge_slm(r, contradicting_answer(), SRC)
    composition = merged.suggestions["nodules.1.composition"]
    # the SLM's value is shown, and the rules' is offered beside it instead of being dropped
    assert composition.value == "cystic"
    assert composition.alternative == "solid"
    # one source alone, or both agreeing, asks nothing
    assert merged.suggestions["nodules.1.margin"].alternative is None
    assert merged.suggestions["nodules.1.echogenicity"].alternative is None
    fields, _ = merge(merged, {}, TIRADS_REGISTRY)
    issues = disagreement_issues(fields, "nodules.1.", "Nốt 1: ")
    assert [i.field for i in issues] == ["nodules.1.composition"]
    assert "Nốt 1: " in issues[0].message
    # each reading is named with the reader that made it
    label = OPTION_LABELS["nodule.composition"]
    assert f"bộ quy tắc đọc “{label['solid']}”, AI đọc “{label['cystic']}”" in issues[0].message


# An SLM nodule that no rule nodule matches is the SLM's alone: nothing is taken from, or compared
# with, the rule nodule that happens to have its number (found 2026-12-02: an isthmus cyst of
# 5 x 4 x 3 mm came out with the 20 x 15 x 10 mm size of a left-lobe rule nodule).
def test_an_unmatched_slm_nodule_takes_nothing_from_another_rule_nodule() -> None:
    r = rules(
        "thùy phải có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9",
        "thùy trái có nhân đặc đồng âm bờ đều kích thước 20 nhân 15 nhân 10",
    )
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "right", (12, 11, 9), composition=CompositionField(value="solid")),
            nodule(2, "isthmus", (5, 4, 3), composition=CompositionField(value="cystic"),
                   echogenicity=EchogenicityField(value="anechoic")),
        ]
    )  # fmt: skip
    merged, _ = merge_slm(r, slm, SRC)
    assert merged.nodule_ids == [1, 2]
    second = {p: s for p, s in merged.suggestions.items() if p.startswith("nodules.2.")}
    assert second["nodules.2.lobe"].value == "isthmus"
    assert second["nodules.2.size"].value == {"length_mm": 5, "width_mm": 4, "ap_mm": 3}
    assert second["nodules.2.composition"].value == "cystic"
    assert second["nodules.2.echogenicity"].value == "anechoic"
    # no value, evidence or reading to choose from the left-lobe nodule
    assert all(s.evidence.source == "slm" and s.alternative is None for s in second.values())
    assert "nodules.2.margin" not in second


# Control: nodules the SLM lists in another order are each compared with their own rule nodule.
def test_each_slm_nodule_is_compared_with_its_own_rule_nodule() -> None:
    r = rules(
        "thùy phải có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9",
        "thùy trái có nhân đặc đồng âm kích thước 20 nhân 15 nhân 10",
    )
    slm = TiradsExtraction(
        nodules=[
            nodule(1, "left", (20, 15, 10),
                   composition=CompositionField(value="mixed_cystic_solid")),
            nodule(2, "right", (12, 11, 9), composition=CompositionField(value="solid")),
        ]
    )  # fmt: skip
    merged, _ = merge_slm(r, slm, SRC)
    s = merged.suggestions
    assert [s["nodules.1.lobe"].value, s["nodules.2.lobe"].value] == ["left", "right"]
    # left nodule: the SLM's reading shown, the rules' reading of the same nodule beside it
    assert s["nodules.1.composition"].value == "mixed_cystic_solid"
    assert s["nodules.1.composition"].alternative == "solid"
    assert s["nodules.1.echogenicity"].value == "isoechoic"  # filled from its own rule nodule
    # right nodule: both read solid, so the rules' evidence and nothing to choose
    assert s["nodules.2.composition"].evidence.source == "rules"
    assert s["nodules.2.composition"].alternative is None
    assert s["nodules.2.echogenicity"].value == "hypoechoic"
    assert merged.nodule_anchors[1] == r.nodule_anchors[2]


def test_lobe_dimensions_in_another_order_are_the_same_reading() -> None:
    r = rules("thùy phải kích thước 18 nhân 16 nhân 45")
    slm = TiradsExtraction(gland=Gland(right_lobe=LobeSize(length_mm=45, width_mm=18, ap_mm=16)))
    merged, _ = merge_slm(r, slm, SRC)
    lobe = merged.suggestions["gland.right_lobe"]
    # the order the physician dictated is kept, and nothing is flagged
    assert lobe.value == {"length_mm": 18.0, "width_mm": 16.0, "ap_mm": 45.0}
    assert lobe.evidence.source == "rules"
    assert lobe.alternative is None


def test_a_physician_choice_clears_the_disagreement() -> None:
    from app.domain.common.fields import merge
    from app.domain.tirads.fields import TIRADS_REGISTRY
    from app.schemas.findings import Override

    r = rules(ONE_NODULE)
    merged, _ = merge_slm(r, contradicting_answer(), SRC)
    # the physician picks the rules' reading ("Chọn …")
    ov = {"nodules.1.composition": Override(value="solid", at="2026-11-20T00:00:00Z")}
    fields, _ = merge(merged, ov, TIRADS_REGISTRY)
    assert fields["nodules.1.composition"].value == "solid"
    assert fields["nodules.1.composition"].alternative is None


def test_as_sole_source_every_value_is_the_slms_and_the_rules_fill_nothing() -> None:
    r = rules(
        "thùy phải 1/3 giữa có nhân đặc giảm âm bờ đều kích thước 12 nhân 11 nhân 9",
        "thùy trái kích thước 15 nhân 14 nhân 40",
    )
    slm = TiradsExtraction(
        nodules=[nodule(1, "right", (12, 11, 9), margin=MarginField(value="irregular"))]
    )
    merged, _ = merge_slm(r, slm, SRC, sole=True)
    s = merged.suggestions
    assert s["nodules.1.margin"].value == "irregular"  # RULES_FIRST does not apply
    assert s["nodules.1.margin"].alternative is None  # no "AI read X, rules read Y" choice
    assert "nodules.1.composition" not in s  # the rules read it, the SLM did not
    assert "gland.left_lobe" not in s
    # the paired nodule keeps the rules' anchor, so a physician's value stays on it
    assert merged.nodule_anchors[1] == r.nodule_anchors[r.nodule_ids[0]]


# Seen in the app, 2026-12-09: "thể tích 8.6 mL" was heard but no volume was filled, because
# the contract had no volume. Schema 1.3 holds every field of the form, so the SLM alone fills
# the whole draft and the rules stay the fallback for when it fails (ADR 0011).
def test_as_sole_source_the_slm_fills_every_field_of_the_form() -> None:
    from app.forms.tirads import get_ontology
    from app.schemas.extraction import DefinitionField, NonMassLesion, Postop, PredominantField

    answer = TiradsExtraction(
        gland=Gland(
            right_lobe=LobeSize(length_mm=14, width_mm=15, ap_mm=16),
            left_lobe=LobeSize(length_mm=18, width_mm=19, ap_mm=20),
            right_lobe_volume_ml=8.6,
            left_lobe_volume_ml=3.4,
            isthmus_thickness_mm=8,
            echotexture="hypo_heterogeneous",
            vascularity="increased",
            moves_on_swallowing=True,
        ),
        nodules=[
            Nodule(
                nodule_id=1,
                location=Location(lobe="left", segment="upper", relation="sát bao giáp"),
                size=NoduleSize(length_mm=8, width_mm=7, ap_mm=9),
                volume_ml=0.3,
                composition=CompositionField(value="mixed_cystic_solid"),
                predominant=PredominantField(value="solid"),
                echogenicity=EchogenicityField(value="hypoechoic"),
                shape=ShapeField(value="taller_than_wide"),
                margin=MarginField(value="smooth"),
                definition=DefinitionField(value="well_defined"),
                echogenic_foci=EchogenicFociField(value=["none"]),
                foci_unspecified=True,
                physician_tirads=PhysicianTiradsField(value="TR4"),
                other_description="tăng sinh mạch",
            )
        ],
        non_mass_lesions=[NonMassLesion(kind="hypoechoic_area", location=Location(lobe="right"))],
        lymph_nodes=LymphNodes(
            right=LymphSide(impression="normal", description="nhóm III"), unsided_description="x"
        ),
        comparison="so với lần trước tăng nhẹ",
        postop=Postop(procedure="right_lobectomy", remnant="none", bed="không thấy tổ chức"),
        physician_impression="nhân thùy trái TR4",
    )
    s = merge_slm(rules("kích thước thùy phải 14x15x16"), answer, SRC, sole=True)[0].suggestions

    assert s["gland.right_lobe_volume"].value == 8.6
    assert s["gland.left_lobe_volume"].value == 3.4
    assert s["gland.mobility"].value == "normal"
    assert s["nodules.1.volume"].value == 0.3
    assert s["nodules.1.detail"].value == "sát bao giáp"
    assert s["nodules.1.foci_unspecified"].value is True
    assert s["comparison"].value == "so với lần trước tăng nhẹ"
    assert s["postop.procedure"].value == "right_lobectomy"
    form = {"nodule." + p.split(".", 2)[2] if p.startswith("nodules.") else p for p in s} | {
        "lymph." + p.split(".", 2)[2] for p in s if p.startswith("lymph.")
    }
    assert {key for key in get_ontology().fields if key not in form} == set()
