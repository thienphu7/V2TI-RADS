"""BI-RADS from the LLM's answer to the printed report, over the API."""

from typing import Any

import pytest

from app.services.rads.birads import BiRadsSystem
from tests.pack_case import Read, read  # noqa: F401  (a fixture)

MASS: dict[str, Any] = {"side": "right", "type": "mass"}


@pytest.fixture(params=["birads-us-2025", "birads-mg-2025"])
def form(request: pytest.FixtureRequest) -> str:
    return str(request.param)


def test_the_physicians_category_is_printed_and_must_be_confirmed(read: Read) -> None:  # noqa: F811
    case = read({"impression__category": "4B"}, {**MASS, "margin": "spiculated"})
    result = case.view()["result"]
    assert (result["computed_category"], result["category"]) == (None, None)
    assert "Phân loại: BI-RADS 4B - nghi ngờ trung bình" in case.text("conclusion")
    assert case.codes("error") == {"CATEGORY_NOT_CONFIRMED"}
    case.put("impression.category", "4B")
    assert not case.codes("error")
    assert "Khuyến nghị: Chẩn đoán mô bệnh học." in case.text("conclusion")


def test_a_mass_never_leaves_its_breast_normal(read: Read) -> None:  # noqa: F811
    case = read({"breast_left__status": "normal"}, MASS)
    description = case.text("description")
    assert "Vú phải: Xem tổn thương 1." in description
    assert "Tuyến vú trái không thấy khối" in description
    assert "không xếp mức" not in case.text("conclusion")


def test_each_breast_keeps_its_own_category(read: Read) -> None:  # noqa: F811
    exam = {
        "breast_right__category": "4A", "breast_left__category": "2", "impression__category": "4A",
    }  # fmt: skip
    description = read(exam, MASS).text("description")
    right, left = description.index("BI-RADS 4A"), description.index("BI-RADS 2")
    assert description.index("Vú phải") < right < description.index("Vú trái") < left


def test_the_speech_engine_gets_the_words_of_the_findings(form: str) -> None:
    terms = BiRadsSystem("data/forms", form).keyterms()
    assert len(terms) <= 100
    assert {"BI-RADS", "bờ tua gai", "hình bầu dục", "phân bố theo phân thùy", "co kéo da"} <= set(
        terms
    )


def test_a_4_without_its_letter_is_a_reminder_in_mammography_only(
    read: Read,  # noqa: F811
    form: str,
) -> None:
    case = read({"impression__category": "4"}, MASS)
    assert ("FOUR_WITHOUT_LETTER" in case.codes()) is (form == "birads-mg-2025")
    case.put("impression.category", "4")
    assert not case.codes("error")
