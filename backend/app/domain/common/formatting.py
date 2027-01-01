"""From formatted lines to printed lines and plain text (ADR 0016), for every RADS system."""

from collections.abc import Sequence

from app.schemas.assessment import ReportLine, ReportSpan, SpanStatus
from app.schemas.formatting import MAX_TEXT, FormattedLine, ListKind, SpanMark

BULLET = "•"


def is_plain(lines: Sequence[FormattedLine]) -> bool:
    """Nothing in these lines needs more than their text."""
    return not any(x.list_kind or x.indent or any(s.marks for s in x.spans) for x in lines)


def _markers(lines: Sequence[FormattedLine]) -> list[str | None]:
    """What each line starts with. A list goes on past the lists nested in it."""
    markers: list[str | None] = []
    counts: dict[int, int] = {}  # the open numbered list at each indent
    for line in lines:
        counts = {
            indent: count
            for indent, count in counts.items()
            if indent < line.indent or (indent == line.indent and line.list_kind is ListKind.NUMBER)
        }
        if line.list_kind is ListKind.NUMBER:
            counts[line.indent] = counts.get(line.indent, 0) + 1
            markers.append(f"{counts[line.indent]}.")
        else:
            markers.append(BULLET if line.list_kind is ListKind.BULLET else None)
    return markers


def _printed(
    lines: Sequence[FormattedLine], status: SpanStatus = SpanStatus.EDITED
) -> list[ReportLine]:
    return [
        ReportLine(
            spans=[ReportSpan(text=s.text, status=status, marks=s.marks) for s in line.spans]
            or [ReportSpan(text="", status=status)],
            indent=line.indent,
            list_kind=line.list_kind,
            marker=marker,
        )
        for line, marker in zip(lines, _markers(lines), strict=True)
    ]


def plain_text(lines: Sequence[FormattedLine]) -> str:
    """The lines as text: list numbers written out, two spaces per step of indent."""
    return "\n".join("  " * line.indent + line.text for line in _printed(lines))


def edited_lines(text: str, formatted: Sequence[FormattedLine] | None) -> list[ReportLine]:
    """Printed lines of a hand-edited section.

    ``text`` is what counts. Formatting made for another text (a version without formatting
    changed the section since) is not used.
    """
    if formatted and plain_text(formatted) == text:
        return _printed(formatted)
    return [
        ReportLine(spans=[ReportSpan(text=t, status=SpanStatus.EDITED)]) for t in text.splitlines()
    ]


def text_and_format(text: str, formatted: list[FormattedLine]) -> tuple[str, list[FormattedLine]]:
    """What a template keeps of a formatted text: its words, and its formatting if it has any."""
    if not formatted:
        return text, []
    words = plain_text(formatted)
    if len(words) > MAX_TEXT:
        raise ValueError(f"the text is longer than {MAX_TEXT} characters")
    return words, [] if is_plain(formatted) else formatted


def template_lines(text: str, formatted: Sequence[FormattedLine]) -> list[ReportLine]:
    """Printed lines of a template's own text; at least one."""
    if formatted:
        return _printed(formatted, SpanStatus.TEXT)
    return [ReportLine(spans=[ReportSpan(text=t)]) for t in text.splitlines() or [""]]


def mark_heading(
    lines: list[ReportLine], heading: str, marks: tuple[SpanMark, ...]
) -> list[ReportLine]:
    """Set the heading that starts a block ("- Thùy phải:"), and nothing after it."""
    if not marks or not lines:
        return lines
    first, *rest = lines[0].spans
    before, found, after = first.text.partition(heading)
    if not found or before not in ("", "- "):
        return lines  # a block that prints no heading
    parts = [(before, ()), (found, marks), (after, ())]
    spans = [first.model_copy(update={"text": t, "marks": m}) for t, m in parts if t]
    return [lines[0].model_copy(update={"spans": [*spans, *rest]}), *lines[1:]]
