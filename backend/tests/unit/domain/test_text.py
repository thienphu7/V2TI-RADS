import pytest

from app.domain.common.text import format_number, rejoin_split_numbers, tokenize, with_digits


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


# Decision (owner, 2026-12-02): with no other dimension around it the pair is tens as well,
# "đường kính hai chín phẩy bốn" is 29.4 (manual test: it was read as 2 and 9.4).
@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("nang đơn thuần đường kính hai chín phẩy bốn mm", [29.4]),
        ("đường kính ba hai chấm tám", [32.8]),
        ("kích thước hai sáu phẩy một mm bờ đều", [26.1]),
    ],
)
def test_two_digits_alone_before_a_decimal_are_tens(spoken, expected) -> None:
    assert values(spoken) == pytest.approx(expected)
    assert all(t.approx for t in tokenize(spoken) if t.value is not None)  # still a guess


def test_a_filler_before_the_decimal_and_diem_as_the_decimal() -> None:
    assert values("chín hờ chấm hai") == [9.2]
    assert values("mười lăm điểm chín") == [15.9]


# D2 (owner, 2026-11-24): in a lobe sentence, "X mươi" + "Y chấm Z" after two dimensions is the
# lobe length X0 followed by the volume Y.Z ("13 nhân 11 nhân 50 3 phẩy 7" read out), never a
# lobe of 53.7 mm: no dictated lobe size has a decimal. Both numbers are marked approximate.
@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        ("thùy trái kích thước mười ba nhân mười một nhân năm mươi ba chấm bảy", [13, 11, 50, 3.7]),
        ("thùy phải mười tám nhân mười sáu nhân bốn mươi lăm phẩy hai", [18, 16, 40, 5.2]),
        ("thì phải kích thước mười một nhân mười nhân năm mươi ba chấm tám", [11, 10, 50, 3.8]),
        (
            "thùy phải kích thước mười một nhân mười một nhân năm mươi tám ba chấm bảy "
            "thùy trái mười ba nhân mười một nhân năm mươi ba chấm bảy",
            [11, 11, 58, 3.7, 13, 11, 50, 3.7],
        ),
    ],
)
def test_lobe_size_with_tens_then_volume_reads_whole_mm(spoken, expected) -> None:
    assert values(spoken) == pytest.approx(expected)
    split = [t for t in tokenize(spoken) if t.value in (50, 40, 3.7, 3.8, 5.2) and t.approx]
    assert split, "the guessed split is marked approximate"


@pytest.mark.parametrize(
    ("spoken", "expected"),
    [
        # a nodule keeps its decimal size, in its own sentence or after the lobe
        ("có nhân đặc kích thước mười nhân tám nhân hai mươi ba chấm năm", [10, 8, 23.5]),
        (
            "thùy phải một phần ba dưới có nhân đặc "
            "kích thước mười nhân tám nhân hai mươi ba chấm năm",
            [1, 3, 10, 8, 23.5],
        ),
        ("nang thùy trái đường kính hai mươi ba chấm năm", [23.5]),
        ("nốt thùy phải kích thước mười nhân tám nhân hai mươi ba chấm năm", [10, 8, 23.5]),
        # fewer than two dimensions before it: not the volume after a lobe size
        ("thùy trái kích thước mười ba nhân năm mươi ba chấm bảy", [13, 53.7]),
        # more dimensions after it: not the last number of the size
        (
            "thùy trái kích thước mười ba nhân mười một nhân năm mươi ba chấm bảy nhân hai",
            [13, 11, 53.7, 2],
        ),
    ],
)
def test_decimal_sizes_outside_the_lobe_volume_case_are_kept(spoken, expected) -> None:
    assert values(spoken) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("lines", "expected"),
    [
        (
            ["thùy phải kích thước mười", "tám nhân mười sáu nhân bốn mươi lăm"],
            ["thùy phải kích thước mười tám nhân mười sáu nhân bốn mươi lăm", ""],
        ),
        (
            ["kích thước hai mươi", "ba nhân mười một nhân chín"],
            ["kích thước hai mươi ba nhân mười một nhân chín", ""],
        ),
    ],
)
def test_tens_cut_from_its_unit_before_a_dimension_are_rejoined(lines, expected) -> None:
    assert rejoin_split_numbers(lines) == expected


def test_lobe_length_and_volume_both_reach_the_report() -> None:
    """D2 with the dictated volume (PR #75): 50 mm goes to the lobe, 3.7 to its volume."""
    from app.domain.common.extraction_result import SegmentInput
    from app.domain.tirads.dictation.extraction import extract

    text = "thùy trái kích thước mười ba nhân mười một nhân năm mươi ba chấm bảy"
    found = extract([SegmentInput(id="s0", text=text)]).suggestions
    lobe, volume = found["gland.left_lobe"], found["gland.left_lobe_volume"]
    assert sorted(v for v in lobe.value.values() if v is not None) == [11, 13, 50]
    assert volume.value == pytest.approx(3.7)
    assert lobe.evidence.fuzzy and volume.evidence.fuzzy  # both come from the guessed split


def test_the_level_shorthand_is_read_only_where_a_form_uses_it() -> None:
    assert with_digits("nốt T4, 9 x 7mm") == "nốt tirads 4 9 nhân 7 mm"
    # a lung report says "T4" for a vertebra and "T2" for a tumour stage
    for said, read in [
        ("Thân đốt sống T4, 9 x 7mm", "thân đốt sống t4 9 nhân 7 mm"),
        ("ung thư phổi T2N0M0, T 2", "ung thư phổi t2n0m0 t 2"),
    ]:
        assert with_digits(said, level_shorthand=False) == read


# -- "năm" is both "year" and "5" (forms other than TI-RADS) ----------------------------------


@pytest.mark.parametrize(
    ("said", "read"),
    [
        # a number of years, typed or spoken
        ("đã bỏ thuốc 8 năm", "đã bỏ thuốc 8 năm"),
        ("đã bỏ thuốc tám năm", "đã bỏ thuốc 8 năm"),
        ("đã bỏ thuốc 14,5 năm", "đã bỏ thuốc 14.5 năm"),
        ("đã bỏ thuốc 14.5 năm", "đã bỏ thuốc 14.5 năm"),
        ("đã bỏ thuốc mười bốn phẩy năm năm", "đã bỏ thuốc 14.5 năm"),
        ("đã bỏ thuốc không phẩy năm năm", "đã bỏ thuốc 0.5 năm"),
        ("bỏ thuốc lá năm năm", "bỏ thuốc lá 5 năm"),
        ("bỏ thuốc được khoảng mười năm", "bỏ thuốc được khoảng 10 năm"),
        ("hút thuốc ba mươi năm", "hút thuốc 30 năm"),
        ("hút thuốc ba mươi lăm năm", "hút thuốc 35 năm"),
        ("cách đây một năm", "cách đây 1 năm"),
        ("mười năm trước", "10 năm trước"),
        ("ổn định hai năm nay", "ổn định 2 năm nay"),
        ("12 tháng một năm một lần", "12 tháng 1 năm 1 lần"),
        # pack-years
        ("hút hai mươi gói năm", "hút 20 gói năm"),
        ("hút 30 gói-năm, đã bỏ mười năm", "hút 30 gói năm đã bỏ 10 năm"),
        ("hút 20 bao năm", "hút 20 bao năm"),
        # a calendar year
        ("ngày 15 tháng 1 năm 2026", "ngày 15 tháng 1 năm 2026"),
        ("ngày 12 tháng 5 năm hai nghìn", "ngày 12 tháng 5 năm 2000"),
        (
            "ngày 12 tháng 5 năm hai nghìn không trăm, nốt 8 mm",
            "ngày 12 tháng 5 năm 2000 nốt 8 mm",
        ),
        ("nốt số năm năm 2025 đo 8 mm", "nốt số 5 năm 2025 đo 8 mm"),
        ("tháng năm năm 2025", "tháng 5 năm 2025"),
        ("so với phim năm 2024", "so với phim năm 2024"),
        (
            "ngày mười lăm tháng một năm hai nghìn không trăm hai mươi sáu",
            "ngày 15 tháng 1 năm 2026",
        ),
        ("tháng chín năm hai ngàn lẻ năm", "tháng 9 năm 2005"),
        ("tháng mười hai năm hai không hai lăm, nốt 6 mm", "tháng 12 năm 2025 nốt 6 mm"),
        # no number at all
        ("so với năm ngoái", "so với năm ngoái"),
        ("sàng lọc hằng năm", "sàng lọc hằng năm"),
        ("hút thuốc nhiều năm", "hút thuốc nhiều năm"),
    ],
)
def test_a_year_is_not_the_digit_five(said: str, read: str) -> None:
    assert with_digits(said, level_shorthand=False, years=True) == read


@pytest.mark.parametrize(
    "said",
    [
        "kích thước năm tám mm",
        "kích thước năm hai không tám mm",
        "nốt số năm 2025 mm khối",
        "phân thùy năm 2025mm khối",
        "kích thước mười năm nhân tám mm",
        "kích thước hai năm nhân mười mm",
        "kích thước mười năm",
        "nốt đường kính hai năm trước đây hai mươi",
        "nốt sáu chấm năm mm",
        "nốt 8 phẩy năm mm",
        "nốt 8 nhân năm mm",
        "phần đặc năm phẩy chín",
        "bốn nhân năm phẩy sáu",
        "phân thùy năm, phân thùy 4 năm",
        "phân thùy bốn, năm và sáu",
        "xương sườn số năm",
        "đốt sống ngực thứ năm",
        "có năm nốt đặc",
        "bệnh nhân sáu mươi năm tuổi",
        "sau tiêm, nốt mười năm mm",
        "thể tích một trăm hai mươi năm mi li mét khối",
    ],
)
def test_the_digit_five_stays_a_five(said: str) -> None:
    read = with_digits(said, level_shorthand=False, years=True)
    assert read == with_digits(said, level_shorthand=False)
    assert "năm" not in read


def test_only_a_form_that_asks_reads_years() -> None:
    """TI-RADS keeps its reading: its prompt and rules were measured with it."""
    assert with_digits("tái khám sau 1 năm") == "tái khám sau 1 5"
