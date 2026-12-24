from app.domain.tirads.dictation.dictated_order import in_dictated_order
from app.schemas.extraction import Gland, LobeSize, Location, Nodule, NoduleSize, TiradsExtraction


def answer(
    lobe: tuple[float, float, float], nodule: tuple[float, float, float]
) -> TiradsExtraction:
    return TiradsExtraction(
        gland=Gland(right_lobe=LobeSize(length_mm=lobe[0], width_mm=lobe[1], ap_mm=lobe[2])),
        nodules=[
            Nodule(
                nodule_id=1,
                location=Location(lobe="right"),
                size=NoduleSize(length_mm=nodule[0], width_mm=nodule[1], ap_mm=nodule[2]),
            )
        ],
    )


def dims(size) -> tuple:
    return (size.length_mm, size.width_mm, size.ap_mm)


# Seen in the app, 2026-12-09: "thùy phải kích thước 18 16 45" came back as 45 x 18 x 16.
def test_sizes_follow_the_dictated_order() -> None:
    lines = ["Thùy phải kích thước 18 16 45 thể tích 6.7", "1/3 giữa kích thước 14 nhân 11 nhân 9."]
    out = in_dictated_order(answer((45, 18, 16), (9, 14, 11)), lines)
    assert dims(out.gland.right_lobe) == (18, 16, 45)
    assert dims(out.nodules[0].size) == (14, 11, 9)


def test_the_last_dictation_of_the_sizes_wins() -> None:
    lines = ["thùy phải 18 16 45", "đọc lại thùy phải 45 16 18"]
    out = in_dictated_order(answer((18, 16, 45), (1, 2, 3)), lines)
    assert dims(out.gland.right_lobe) == (45, 16, 18)


def test_sizes_not_dictated_in_a_row_stay_as_answered() -> None:
    lines = ["thùy phải 18 mm, rộng 16, dày 7 rồi 45"]
    out = in_dictated_order(answer((45, 18, 16), (1, 2, 3)), lines)
    assert dims(out.gland.right_lobe) == (45, 18, 16)
    assert dims(out.nodules[0].size) == (1, 2, 3)
