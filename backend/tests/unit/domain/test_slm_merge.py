from app.domain.dictation.extraction import SegmentInput, extract
from app.domain.dictation.slm_merge import SlmSource, merge_slm
from app.schemas.extraction import (
    CompositionField,
    EchogenicFociField,
    Gland,
    LobeSize,
    Location,
    LymphNodes,
    LymphSide,
    MarginField,
    Nodule,
    NoduleSize,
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


def test_rules_keep_nodule_features_and_the_slm_fills_the_rest() -> None:
    r = rules(ONE_NODULE)
    merged, filled = merge_slm(r, contradicting_answer(), SRC)
    s = merged.suggestions
    # on a nodule's features the rules win when both read one (RULES_FIRST)
    assert s["nodules.1.composition"].value == "solid"
    assert s["nodules.1.composition"].evidence.source == "rules"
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
    assert merged.suggestions["nodules.1.size"].evidence.source == "rules"
    assert merged.suggestions["nodules.1.margin"].value == "lobulated"
    kept, _ = merge_slm(r, slm, SRC, slm_first=False)
    assert kept.suggestions["nodules.1.size"].evidence.source == "rules"


def test_the_slm_nodule_count_wins() -> None:
    r = rules(
        "thùy phải có nhân đặc giảm âm kích thước 12 nhân 11 nhân 9",
        "thùy trái có nhân đặc đồng âm kích thước 5 nhân 4 nhân 4",
    )
    slm = TiradsExtraction(nodules=[nodule(1, "isthmus", (30, 30, 30))])
    merged, _ = merge_slm(r, slm, SRC)
    assert merged.nodule_ids == [1]
    assert merged.suggestions["nodules.1.lobe"].value == "isthmus"
    assert not [p for p in merged.suggestions if p.startswith("nodules.2.")]
    # filling gaps only, the SLM never removes or adds nodules when it reads fewer
    kept, _ = merge_slm(r, slm, SRC, slm_first=False)
    assert kept.nodule_ids == [1, 2]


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
