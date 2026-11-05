import pytest

from app.domain.dictation.text import format_number, tokenize


def values(text: str) -> list[float]:
    return [t.value for t in tokenize(text) if t.value is not None]


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("mười một nhân mười một nhân năm mươi tám", [11, 11, 58]),
        ("BỐN CHẤM HAI HAI PHẨY BẢY NĂM CHẤM HAI KHÔNG CHẤM KHÔNG BA", [4.2, 2.7, 5.2, 0.03]),
        ("mười một nhân mười một nhân năm tám ba chấm bảy", [11, 11, 58, 3.7]),
        ("sáu chấm không năm", [6.05]),
        ("không chấm bảy tám", [0.78]),
        ("hai mươi lăm chấm một", [25.1]),
        ("bốn lăm", [45]),
        ("một trăm linh năm", [105]),
    ],
)
def test_spoken_numbers_are_converted_to_values(spoken: str, expected: list[float]) -> None:
    assert values(spoken) == pytest.approx(expected)


def test_typed_numbers_and_abbreviations_share_the_spoken_form() -> None:
    tokens = tokenize("KT 11,5x9 T4 1/3 dưới")
    texts = [t.text for t in tokens]
    assert texts == ["kích", "thước", "#", "nhân", "#", "tirads", "#", "#", "phần", "#", "dưới"]
    assert values("KT 11,5x9 T4") == [11.5, 9, 4]


def test_negation_khong_is_not_read_as_zero() -> None:
    assert [t.text for t in tokenize("bờ không đều")] == ["bờ", "không", "đều"]


def test_both_sides_phrase_is_not_a_number() -> None:
    assert values("hạch cổ hai bên bình thường") == []


def test_format_number_drops_trailing_zeros() -> None:
    assert format_number(11.0) == "11"
    assert format_number(0.030) == "0.03"
