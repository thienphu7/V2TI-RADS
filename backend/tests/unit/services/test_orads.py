"""O-RADS from the LLM's answer to the printed report, over the API."""

import pytest

from tests.pack_case import Read, read  # noqa: F401  (a fixture)

CYST = {"side": "right", "origin": "ovarian", "type": "simple_cyst", "size": {"length_mm": 40}}


@pytest.fixture
def form() -> str:
    return "orads-us-2022"


def test_management_follows_menopause(read: Read) -> None:  # noqa: F811
    case = read({"exam__menopause": "pre"}, CYST)
    assert case.view()["result"]["category"] == "2"
    assert "Khuyến nghị: Không cần theo dõi thêm." in case.text("conclusion")
    case.put("exam.menopause", "post_late")
    assert "Khuyến nghị: Siêu âm lại sau 12 tháng." in case.text("conclusion")


def test_age_stands_in_only_where_the_standard_allows_it(read: Read) -> None:  # noqa: F811
    silent = read({}, CYST).view()["result"]
    assert "MENOPAUSE_FROM_AGE" not in silent["notices"]
    unsure = read({"exam__menopause": "uncertain"}, CYST)  # the patient is under 50
    assert "MENOPAUSE_FROM_AGE" in unsure.view()["result"]["notices"]
    assert "Không cần theo dõi thêm." in unsure.text("conclusion")
    hysterectomy = read({"uterus__status": "absent"}, CYST)
    assert "MENOPAUSE_FROM_AGE" in hysterectomy.view()["result"]["notices"]


def test_an_ovary_that_is_not_seen_is_not_category_0(read: Read) -> None:  # noqa: F811
    seen = {"ovary_right__status": "normal", "ovary_left__status": "not_seen"}
    case = read({**seen, "adnexa__lesion": "none"})
    assert case.view()["result"]["category"] == "1"
    assert "Không quan sát thấy buồng trứng" in case.text("description")


@pytest.mark.parametrize("origin", ["ovarian", "uncertain", None])
def test_one_ovary_says_nothing_of_the_other(read: Read, origin: str | None) -> None:  # noqa: F811
    lesion = {k: v for k, v in {**CYST, "origin": origin}.items() if v}
    case = read({"ovary_left__status": "normal"}, lesion)
    found = case.text("description")
    assert "Buồng trứng trái không thấy bất thường" in found
    assert "Buồng trứng phải không thấy bất thường" not in found


def test_a_colour_score_is_not_a_category(read: Read) -> None:  # noqa: F811
    solid = {"type": "solid", "contour": "smooth", "shadowing": "absent", "color_score": "2"}
    result = read({}, {**CYST, **solid}).view()["nodules"][0]["result"]
    assert result["category"] == "4"


@pytest.mark.parametrize(
    ("route", "said"),
    [
        (["transabdominal"], "Siêu âm phụ khoa đường bụng."),
        (["transvaginal"], "Siêu âm phụ khoa đầu dò âm đạo."),
        (["transvaginal", "transabdominal"], "Siêu âm phụ khoa đầu dò âm đạo, đường bụng."),
    ],
)
def test_the_dictated_route_replaces_the_default_one(
    read: Read,  # noqa: F811
    route: list[str],
    said: str,
) -> None:
    assert read({"exam__route": route}).text("technique") == said


def test_the_default_technique_is_printed_when_no_route_was_said(read: Read) -> None:  # noqa: F811
    assert "phối hợp đường bụng" in read({}).text("technique")


def test_nothing_is_said_of_the_endometrium_after_hysterectomy(read: Read) -> None:  # noqa: F811
    case = read({"uterus__status": "absent"}, CYST)
    assert "Đã cắt tử cung" in case.text("description")
    assert "ội mạc" not in case.text("description")
    told = read({"uterus__status": "absent", "endometrium__thickness_mm": 4})
    assert "4" in told.text("description").split("Nội mạc tử cung")[1]  # a dictated value stays
    assert "Nội mạc tử cung đều" in read({"uterus__status": "fibroid"}).text("description")


def test_a_normal_ovary_beside_a_lesion_of_uncertain_origin(read: Read) -> None:  # noqa: F811
    exam = {"ovary_right__status": "normal"}
    assert "NORMAL_WITH_LESION" not in read(exam, {**CYST, "origin": "uncertain"}).codes()
    assert "NORMAL_WITH_LESION" in read(exam, CYST).codes()
