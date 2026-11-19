import pytest

from app.domain.dictation.text import format_number, rejoin_split_numbers, tokenize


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


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (["kt mười một", "chấm ba nhân mười"], ["kt mười một chấm ba nhân mười", ""]),
        (["sáu chấm", "không năm"], ["sáu chấm không năm", ""]),
        (["11.3 x 10", ".3 x 9.2"], ["11.3 x 10 chấm 3 x 9.2", ""]),
    ],
)
def test_numbers_cut_by_an_utterance_boundary_are_rejoined(lines, expected) -> None:
    assert rejoin_split_numbers(lines) == expected


@pytest.mark.parametrize(
    "lines",
    [
        ["tirads ba", "không có vi vôi hóa"],  # a negation, not a digit
        ["nhân mười một", "không vôi hóa"],
        ["tirads bốn", "mười hai nhân mười"],  # two numbers, nothing joining them
        ["kích thước năm mươi", "ba phẩy bảy"],  # a size and a volume
        ["kt mười", "một chấm ba"],
        ["thùy phải có nhân", "đặc giảm âm"],  # "nhân" the nodule
        ["kích thước bốn nhân ba nhân hai", "nhân đặc giảm âm"],
        ["bờ đều giới hạn rõ.", "mười hai nhân mười"],
    ],
)
def test_lines_not_split_inside_a_number_are_left_alone(lines) -> None:
    assert rejoin_split_numbers(lines) == lines


def test_a_digit_before_a_tens_number_is_not_paired() -> None:
    assert values("năm bốn mươi lăm") == [5, 45]  # not 54 and a stray "mươi lăm"
    assert values("năm tám") == [58]


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (
            ["không thấy nhân", "hai bên không thấy hạch"],
            ["không thấy nhân", "hai bên không thấy hạch"],
        ),
        (["có nhân", "ba nhân hai"], ["có nhân", "ba nhân hai"]),
        (["kích thước 12 nhân", "10 nhân 9"], ["kích thước 12 nhân 10 nhân 9", ""]),
    ],
)
def test_the_word_nhan_ends_a_line_without_a_number_before_it(lines, expected) -> None:
    assert rejoin_split_numbers(lines) == expected


# "hai chín chấm bốn" is 29.4 when another dimension of the size is 10 or more; with only small
# dimensions it stays two numbers ("KT ba hai chấm tám hai chấm chín" = 3 x 2.8 x 2.9).
@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("kích thước hai chín chấm bốn nhân mười một nhân chín", [29.4, 11, 9]),
        ("bảy nhân hai sáu chấm một nhân mười", [7, 26.1, 10]),
        ("hai chín chấm bốn hai ba chấm tám mười chín chấm chín", [29.4, 23.8, 19.9]),
        ("kích thước ba hai chấm tám hai chấm chín", [3, 2.8, 2.9]),
        ("BỐN CHẤM HAI HAI PHẨY BẢY NĂM CHẤM HAI", [4.2, 2.7, 5.2]),
    ],
)
def test_two_digits_before_a_decimal_are_tens_in_a_large_size(spoken, expected) -> None:
    assert values(spoken) == pytest.approx(expected)


def test_a_filler_before_the_decimal_and_diem_as_the_decimal() -> None:
    assert values("chín hờ chấm hai") == [9.2]
    assert values("mười lăm điểm chín") == [15.9]
