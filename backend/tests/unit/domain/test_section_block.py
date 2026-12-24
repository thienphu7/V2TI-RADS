"""The "section" template block: an organ section with a default phrase that dictation replaces.

Most of a Lung-RADS or PI-RADS report is organ sections the physician reads only when they are
abnormal (plan K1). The default phrase stays marked until confirmed, like the TI-RADS ones.
"""

import pytest
from pydantic import ValidationError

from app.domain.tirads.render import ReportContext, default_labels, render_report
from app.schemas.assessment import ReportDocument, SpanStatus
from app.schemas.findings import FieldState, FieldStatus, FieldValue
from app.schemas.reports import Order
from app.schemas.templates import BlockType, ReportTemplate, TemplateBlock, TemplateKind
from app.services.seed import PATIENTS

PLEURA = TemplateBlock(
    type=BlockType.SECTION,
    id="pleura",
    title="Màng phổi",
    default_phrase="Không thấy tràn dịch, tràn khí màng phổi.",
    fields=("pleura.text",),
)
HEART = TemplateBlock(
    type=BlockType.SECTION,
    id="heart",
    title="Tim, màng ngoài tim",
    default_phrase="Bóng tim không to, không tràn dịch màng ngoài tim.",
    fields=("heart.text", "heart.pericardium"),
)


def template(*blocks: TemplateBlock, phrases: dict[str, str] | None = None) -> ReportTemplate:
    return ReportTemplate(
        id="synthetic-ct",
        name="CT ngực (thử)",
        kind=TemplateKind.CUSTOM,
        technique="Chụp CLVT ngực liều thấp.",
        blocks=list(blocks),
        phrases=phrases or {},
    )


def state(path: str, value: FieldValue, status: FieldStatus = FieldStatus.SUGGESTED) -> FieldState:
    return FieldState(path=path, value=value, status=status)


def render(
    tpl: ReportTemplate, fields: list[FieldState] | None = None, confirmed: tuple[str, ...] = ()
) -> ReportDocument:
    return render_report(
        ReportContext(
            template=tpl,
            patient=PATIENTS[0],
            order=Order(ordered_at="2026-12-08T08:00:00"),
            fields={f.path: f for f in fields or []},
            nodule_ids=[],
            assessments={},
            confirmed_defaults=confirmed,
        )
    )


def description(doc: ReportDocument) -> list[list[tuple[str, SpanStatus]]]:
    section = next(s for s in doc.sections if s.key == "description")
    return [[(sp.text, sp.status) for sp in line.spans] for line in section.lines]


def section_defaults(doc: ReportDocument) -> list[str]:
    """Pending section defaults (the conclusion is still the TI-RADS one and adds its own)."""
    return [k for k in doc.defaults_in_use if k.startswith("section.")]


def test_an_undictated_section_prints_its_default_phrase_marked_as_default() -> None:
    doc = render(template(PLEURA))
    assert description(doc) == [
        [
            ("- Màng phổi: ", SpanStatus.TEXT),
            ("Không thấy tràn dịch, tràn khí màng phổi.", SpanStatus.DEFAULT),
        ]
    ]
    assert section_defaults(doc) == ["section.pleura"]


def test_a_confirmed_default_is_no_longer_pending() -> None:
    doc = render(template(PLEURA), confirmed=("section.pleura",))
    assert description(doc)[0][1][1] is SpanStatus.DEFAULT_CONFIRMED
    assert section_defaults(doc) == []


def test_dictation_replaces_the_default_phrase() -> None:
    doc = render(template(PLEURA), [state("pleura.text", "ít dịch khoang màng phổi trái dày 3 mm")])
    assert description(doc) == [
        [
            ("- Màng phổi: ", SpanStatus.TEXT),
            ("Ít dịch khoang màng phổi trái dày 3 mm.", SpanStatus.SUGGESTED),
        ]
    ]
    assert section_defaults(doc) == []


def test_each_dictated_field_of_a_section_is_printed_in_order() -> None:
    doc = render(
        template(HEART),
        [
            state("heart.pericardium", "tràn dịch màng ngoài tim lượng ít", FieldStatus.CONFIRMED),
            state("heart.text", "bóng tim to"),
        ],
    )
    assert description(doc) == [
        [
            ("- Tim, màng ngoài tim: ", SpanStatus.TEXT),
            ("Bóng tim to.", SpanStatus.SUGGESTED),
            (" ", SpanStatus.TEXT),
            ("Tràn dịch màng ngoài tim lượng ít.", SpanStatus.CONFIRMED),
        ]
    ]


def test_an_empty_dictation_keeps_the_default() -> None:
    doc = render(template(PLEURA), [state("pleura.text", "  ")])
    assert section_defaults(doc) == ["section.pleura"]


def test_the_template_phrases_can_reword_a_section_default() -> None:
    doc = render(template(PLEURA, phrases={"section.pleura": "Màng phổi bình thường."}))
    assert description(doc)[0][1] == ("Màng phổi bình thường.", SpanStatus.DEFAULT)


def test_a_section_without_a_default_and_without_dictation_is_missing() -> None:
    bare = TemplateBlock(type=BlockType.SECTION, id="bones", title="Xương", fields=("bones.text",))
    doc = render(template(bare))
    assert description(doc) == [
        [("- Xương: ", SpanStatus.TEXT), ("[xương?]", SpanStatus.MISSING)],
    ]
    assert section_defaults(doc) == []


def test_a_disabled_section_is_not_printed() -> None:
    off = PLEURA.model_copy(update={"enabled": False})
    assert description(render(template(off, HEART)))[0][0][0] == "- Tim, màng ngoài tim: "


def test_reminders_name_a_section_default_by_its_title() -> None:
    labels = default_labels(template(PLEURA, HEART))
    assert labels["section.pleura"] == "màng phổi"
    assert labels["section.heart"] == "tim, màng ngoài tim"
    assert labels["mobility"] == "di động theo nhịp nuốt"  # the TI-RADS labels stay


def test_a_section_block_needs_an_id() -> None:
    with pytest.raises(ValidationError):
        TemplateBlock(type=BlockType.SECTION, title="Màng phổi")
