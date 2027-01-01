"""Formatted lines: the numbers they print and the plain text that stands for them."""

import pytest
from pydantic import ValidationError

from app.domain.common.formatting import edited_lines, is_plain, plain_text
from app.schemas.formatting import MAX_INDENT, FormattedLine, ListKind, SpanMark


def line(text: str, kind: str | None = None, indent: int = 0, *marks: str) -> FormattedLine:
    spans = [{"text": text, "marks": marks}]
    return FormattedLine.model_validate({"spans": spans, "list_kind": kind, "indent": indent})


def test_a_numbered_list_keeps_its_numbers_as_plain_text() -> None:
    lines = [line("Kết luận:"), line("Nhân giáp", "number"), line("Hạch viêm", "number")]
    assert plain_text(lines) == "Kết luận:\n1. Nhân giáp\n2. Hạch viêm"


@pytest.mark.parametrize(
    ("lines", "markers"),
    [
        # a nested list does not stop the one around it, and starts again under the next item
        (
            [("number", 0), ("number", 1), ("number", 1), ("number", 0), ("number", 1)],
            ["1.", "1.", "2.", "2.", "1."],
        ),
        ([("number", 0), (None, 0), ("number", 0)], ["1.", None, "1."]),
        ([("number", 0), ("bullet", 0), ("number", 0)], ["1.", "•", "1."]),
        ([("number", 0), ("bullet", 1), ("number", 0)], ["1.", "•", "2."]),
    ],
)
def test_numbers_follow_the_lists(
    lines: list[tuple[str | None, int]], markers: list[str | None]
) -> None:
    formatted = [line("x", kind, indent) for kind, indent in lines]
    assert [x.marker for x in edited_lines(plain_text(formatted), formatted)] == markers


def test_plain_text_keeps_the_indent_as_spaces() -> None:
    assert plain_text([line("a", "bullet"), line("b", "bullet", 2)]) == "• a\n    • b"


def test_edited_lines_carry_marks_and_lists() -> None:
    formatted = [line("Nhân giáp", "number", 1, "bold", "underline")]
    (printed,) = edited_lines(plain_text(formatted), formatted)
    assert printed.list_kind is ListKind.NUMBER and printed.indent == 1
    assert printed.spans[0].marks == (SpanMark.BOLD, SpanMark.UNDERLINE)
    assert printed.text == "1. Nhân giáp"


def test_formatting_of_another_text_is_not_used() -> None:
    """A version that does not know formatting may have changed the text alone."""
    (printed,) = edited_lines("Văn bản khác", [line("Nhân giáp", "number", 0, "bold")])
    assert printed.text == "Văn bản khác" and printed.spans[0].marks == ()


def test_text_without_formatting_prints_as_before() -> None:
    printed = edited_lines("a\n\n  b", None)
    assert [x.model_dump(mode="json") for x in printed] == [
        {
            "spans": [{"text": t, "status": "edited", "field": None, "default_key": None}],
            "indent": 0,
        }
        for t in ("a", "", "  b")
    ]


def test_marks_are_kept_once_in_one_order_and_equal_neighbours_join() -> None:
    spans = [
        {"text": "Nhân ", "marks": ["italic", "bold", "bold"]},
        {"text": "", "marks": []},
        {"text": "giáp", "marks": ["bold", "italic"]},
        {"text": " phải"},
    ]
    formatted = FormattedLine.model_validate({"spans": spans})
    assert [(s.text, s.marks) for s in formatted.spans] == [
        ("Nhân giáp", (SpanMark.BOLD, SpanMark.ITALIC)),
        (" phải", ()),
    ]


def test_a_line_break_inside_a_span_does_not_make_two_lines() -> None:
    assert plain_text([line("một\nhai\u2028ba")]) == "một hai ba"


def test_plain_lines_are_told_from_formatted_ones() -> None:
    assert is_plain([line("a"), line("")])
    assert not is_plain([line("a", None, 1)])
    assert not is_plain([line("a", "bullet")])
    assert not is_plain([line("a", None, 0, "italic")])


@pytest.mark.parametrize(
    "bad",
    [
        {"spans": [], "indent": MAX_INDENT + 1},
        {"spans": [], "indent": -1},
        {"spans": [], "list_kind": "roman"},
        {"spans": [{"text": "a", "marks": ["blink"]}]},
        {"spans": [{"text": "a", "color": "red"}]},
        {"spans": [{"text": "a"}] * 501},
    ],
)
def test_formatting_outside_the_scope_is_refused(bad: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        FormattedLine.model_validate(bad)
