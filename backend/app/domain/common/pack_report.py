"""The report of any form pack, from its ``report`` block, the template and the results (ADR 0017).

What holds for every pack, by test: neither an abnormal value nor a lesion in its place comes with
the normal sentence of a section; a value is printed or returned as not printed, also when its
section is switched off; the normal conclusion needs the physician's
statement, no lesion and a complete exam.
"""

from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from itertools import chain

from app.domain.common.formatting import edited_lines, mark_heading, template_lines
from app.domain.common.registry import LESION_PREFIX, field_key
from app.domain.common.text import format_number
from app.forms.fields import FieldKind
from app.forms.ontology import PackOntology, PackValue
from app.forms.report import CLINICAL_DIAGNOSIS, PackReport, PackSection
from app.messages.pack import PACK_DEFAULT_LABEL, PACK_TEXT
from app.messages.vi import SECTION_TITLES
from app.schemas.assessment import (
    ReportDocument,
    ReportLine,
    ReportSection,
    ReportSpan,
    SpanStatus,
)
from app.schemas.findings import FieldState, FieldStatus, FieldValue
from app.schemas.formatting import FormattedLine
from app.schemas.rads_result import ExamResult, LesionResult
from app.schemas.reports import Order
from app.schemas.templates import BlockType, ReportTemplate, TemplateBlock

EXAM_CATEGORY = "impression.category"
OTHER_CONCLUSION = "impression.other"
LESION_CATEGORY = "physician_category"
NO_LESION_PHRASE = "conclusion_none"  # `phrases` key of a template
_STATUS = {
    FieldStatus.CONFIRMED: SpanStatus.CONFIRMED,
    FieldStatus.SUGGESTED: SpanStatus.SUGGESTED,
    FieldStatus.MISSING: SpanStatus.MISSING,
    FieldStatus.UNKNOWN: SpanStatus.MISSING,
}


def has_lesion_category(onto: PackOntology) -> bool:
    """Whether the standard gives each lesion a category (BI-RADS gives one to the breast)."""
    return LESION_PREFIX + LESION_CATEGORY in onto.fields


@dataclass(frozen=True)
class PackReportContext:
    """Everything the renderer needs; all derived, nothing stored.

    ``exam.category`` and ``exam.management`` are the printed ones: the physician's category when
    it is confirmed.
    """

    name: str  # of the classification ("PI-RADS")
    onto: PackOntology
    layout: PackReport
    template: ReportTemplate
    order: Order
    fields: Mapping[str, FieldState]
    nodule_ids: Sequence[int]
    lesions: Mapping[int, LesionResult]
    exam: ExamResult
    section_edits: Mapping[str, str] = field(default_factory=dict)
    section_formats: Mapping[str, Sequence[FormattedLine]] = field(default_factory=dict)
    confirmed_defaults: Collection[str] = ()


def default_key(section: str) -> str:
    """Default-phrase key of a section, as confirmed and listed in reminders."""
    return f"section.{section}"


def default_label(title: str) -> str:
    """Name of the normal sentence of a section."""
    return PACK_DEFAULT_LABEL.format(title=_lower(title))


def default_labels(template: ReportTemplate) -> dict[str, str]:
    """Names of the normal sentences a template can print without dictation."""
    return {
        default_key(b.id): default_label(b.title)
        for b in template.blocks
        if b.type is BlockType.SECTION and b.id
    }


def _lower(text: str) -> str:
    """First letter in lower case, unless the word is an abbreviation ("PSA")."""
    return text if text[1:2].isupper() else text[:1].lower() + text[1:]


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".")
    return text[:1].upper() + text[1:]


def _text(text: str) -> ReportSpan:
    return ReportSpan(text=text)


def _joined(parts: Sequence[Sequence[ReportSpan]], between: str) -> list[ReportSpan]:
    """Groups of spans with a text between them."""
    return list(chain(*([*([_text(between)] if i else []), *p] for i, p in enumerate(parts))))


@dataclass(frozen=True)
class _Lesions:
    """Ids of the lesions of a place."""

    inside: list[int] = field(default_factory=list)
    near: list[int] = field(default_factory=list)  # it fits what is known, the rest is open
    unplaced: list[int] = field(default_factory=list)  # nothing says where: it may be there


class _Builder:
    def __init__(self, ctx: PackReportContext) -> None:
        self.ctx = ctx
        self.defaults_in_use: list[str] = []
        self.said: set[str] = set()  # paths the report says
        blocks = [b for b in ctx.template.blocks if b.type is BlockType.LESIONS]
        self.lesion_name = blocks[0].title if blocks else ctx.layout.lesion_name

    # -- values ----------------------------------------------------------------
    def value(self, path: str) -> FieldValue:
        st = self.ctx.fields.get(path)
        return None if st is None or st.value in ("", []) else st.value

    def undetermined(self, path: str) -> bool:
        """The physician marked the field as not determinable."""
        st = self.ctx.fields.get(path)
        return st is not None and st.status is FieldStatus.UNKNOWN

    def span(self, path: str, text: str) -> ReportSpan:
        self.said.add(path)
        st = self.ctx.fields.get(path)
        status = _STATUS[st.status if st else FieldStatus.MISSING]
        return ReportSpan(text=text, status=status, field=path)

    @staticmethod
    def asked(path: str, text: str = PACK_TEXT["describe"]) -> ReportSpan:
        return ReportSpan(text=text, status=SpanStatus.MISSING, field=path)

    def chosen(self, path: str) -> list[PackValue]:
        """The values of a choice or multi field."""
        value, options = self.value(path), self.ctx.onto.values_of(field_key(path))
        listed = value if isinstance(value, list) else [value]
        return [options[v] for v in listed if isinstance(v, str) and v in options]

    def phrase(self, path: str, labelled: bool = False) -> str | None:
        """A value as the report says it; None when there is none."""
        value, spec = self.value(path), self.ctx.onto.fields[field_key(path)]
        label = spec.report_label or _lower(spec.label)
        if value is None:
            return f"{label}: {PACK_TEXT['undetermined']}" if self.undetermined(path) else None
        if isinstance(value, bool):
            return label if value else f"{label}: {PACK_TEXT['no']}"
        if spec.kind in (FieldKind.CHOICE, FieldKind.MULTI):
            values = self.chosen(path)
            text = ", ".join(v.report or _lower(v.label) for v in values)
            if spec.report_label:
                return f"{label} {text}"
            return text if all(v.report for v in values) else f"{label}: {text}"
        if isinstance(value, dict):
            order = [*(spec.axes or ()), *value]
            axes = [value[a] for a in dict.fromkeys(order) if value.get(a) is not None]
            return f"{label} {' x '.join(format_number(float(mm)) for mm in axes if mm)} mm"
        if isinstance(value, int | float):
            return f"{label}: {format_number(value)}"
        text = str(value).strip().rstrip(".")
        return f"{label}: {text}" if labelled or spec.report_label else text

    def found(self, path: str, labelled: bool = False) -> list[ReportSpan]:
        """A field's value, or what code computed for an empty one (``ExamResult.measures``)."""
        text = self.phrase(path, labelled)
        computed = self.ctx.exam.measures.get(path)
        if text is None and computed is not None:
            label = _lower(self.ctx.onto.fields[path].label)
            text = f"{label}: {format_number(computed)}"
            return [ReportSpan(text=text, status=SpanStatus.SUGGESTED, field=path)]
        return [self.span(path, text)] if text else []

    def row(self, paths: Sequence[str], between: str = ", ") -> list[ReportSpan]:
        """The values of a sentence, its first letter in upper case."""
        spans = _joined([s for p in paths if (s := self.found(p))], between)
        if spans:
            spans[0] = spans[0].model_copy(update={"text": _sentence(spans[0].text)})
            spans.append(_text("."))
        return spans

    # -- sections of the description ---------------------------------------------
    def checked(self, section: PackSection) -> list[str]:
        """The fields of a section that can say "nothing abnormal"."""
        values_of = self.ctx.onto.values_of
        return [f for f in section.fields if any(v.benign for v in values_of(f).values())]

    def abnormal(self, section: PackSection) -> bool:
        """Whether a field that can be normal is said not to be."""
        return any(not v.benign for f in self.checked(section) for v in self.chosen(f))

    def holds(self, path: str, wanted: Collection[str]) -> bool:
        """Whether a field has one of these values."""
        value = self.value(path)
        return any(v in wanted for v in (value if isinstance(value, list) else [value]))

    def lesions_in(self, section: PackSection) -> _Lesions:
        """The lesions in the place of a section, by what its fields say of where they are."""
        found = _Lesions()
        for nid in self.ctx.nodule_ids if section.lesions else ():
            fits: list[bool | None] = []  # None: not said, or left open
            for key, wanted in section.lesions.items():
                (path,) = self.lesion_paths(nid, [key])
                unsure = self.value(path) is None or self.holds(
                    path, section.lesions_unsure.get(key, ())
                )
                fits.append(None if unsure else self.holds(path, wanted))
            if False in fits:
                continue  # it is elsewhere
            (found.inside if all(fits) else found.near if any(fits) else found.unplaced).append(nid)
        return found

    def examined(self, section: PackSection) -> bool:
        """Whether the exam covered the organ of a section ("siêu âm vú phải" leaves one out)."""
        return not any(self.holds(path, v) for path, v in section.not_examined.items())

    def spoken_against(self, section: PackSection) -> bool:
        """Whether something said elsewhere would make the normal sentence wrong."""
        for key, values in section.no_default.items():
            of_lesion = key.startswith(LESION_PREFIX)
            paths = [self.lesion_paths(n, [key])[0] for n in self.ctx.nodule_ids]
            if any(self.holds(path, values) for path in (paths if of_lesion else [key])):
                return True
        return False

    def lesion_names(self, ids: Sequence[int]) -> str:
        """Lesions by number: "tổn thương 1, 3"."""
        numbers = [str(i) for i, nid in enumerate(self.ctx.nodule_ids, start=1) if nid in ids]
        return f"{_lower(self.lesion_name)} {', '.join(numbers)}"

    def section_spans(self, section: PackSection, normal: str | None) -> list[ReportSpan]:
        """What was said of a section, one sentence per field."""
        onto, checked = self.ctx.onto, self.checked(section)
        parts: list[list[ReportSpan]] = []
        rest = list(section.fields)
        if (
            normal
            and checked
            and all(self.value(f) for f in checked)
            and not self.abnormal(section)
        ):
            parts.append([self.span(checked[0], f"{_sentence(normal)}.")])
            self.said.update(checked)
            rest = [f for f in rest if f not in checked]
        texts = [f for f in rest if onto.fields[f].kind is FieldKind.TEXT]
        for path in rest:
            wordless = bool(self.chosen(path)) and not all(v.report for v in self.chosen(path))
            if wordless and texts and any(self.value(t) for t in texts):
                self.said.add(path)  # "other": the description says what it is
                continue
            spans = self.row([path])
            if spans and wordless and texts:
                spans += [_text(" "), self.asked(texts[0])]
            if spans:
                parts.append(spans)
        return _joined(parts, " ")

    def section(self, key: str, block: TemplateBlock) -> list[ReportLine]:
        """An organ section: what was said, else its normal sentence, marked as a default."""
        section = self.ctx.layout.sections.get(key)
        if section is None:
            return []
        if not block.enabled and not self.worth_printing(section):
            return []
        normal = block.default_phrase or section.normal
        lesions = self.lesions_in(section)
        here = sorted([*lesions.inside, *lesions.near], key=self.ctx.nodule_ids.index)
        spans = self.section_spans(section, None if here else normal)
        if not spans and here:
            text = PACK_TEXT["see_lesions"].format(lesions=self.lesion_names(here))
            spans = [_text(f"{_sentence(text)}.")]
        if not spans and not self.examined(section):
            return []
        if not spans and normal and not lesions.unplaced and not self.spoken_against(section):
            spans = [self.default(default_key(key), f"{_sentence(normal)}.")]
        if not spans:
            ask = PACK_TEXT["ask"].format(label=_lower(block.title))
            spans = [self.asked(section.fields[0], ask)]
        line = ReportLine(spans=[_text(f"- {block.title}: "), *spans])
        return mark_heading([line], f"{block.title}:", block.heading_marks)

    def worth_printing(self, section: PackSection) -> bool:
        """Whether a section that is switched off has anything but normal values."""
        checked = self.checked(section)
        others = [f for f in section.fields if f not in checked]
        return self.abnormal(section) or any(self.value(f) is not None for f in others)

    def default(self, key: str, text: str) -> ReportSpan:
        confirmed = key in self.ctx.confirmed_defaults
        if not confirmed and key not in self.defaults_in_use:
            self.defaults_in_use.append(key)
        status = SpanStatus.DEFAULT_CONFIRMED if confirmed else SpanStatus.DEFAULT
        return ReportSpan(text=text, status=status, default_key=key)

    # -- lesions -----------------------------------------------------------------
    def lesion_paths(self, nid: int, keys: Sequence[str]) -> list[str]:
        """Concrete paths of ``nodule.*`` keys."""
        return [f"nodules.{nid}.{key.removeprefix(LESION_PREFIX)}" for key in keys]

    def lesions(self, block: TemplateBlock) -> list[ReportLine]:
        """Every lesion, also when the block is switched off; else the statement about them."""
        lines: list[ReportLine] = []
        for index, nid in enumerate(self.ctx.nodule_ids, start=1):
            rows = [self.row(self.lesion_paths(nid, keys)) for keys in self.ctx.layout.lesion_lines]
            rows = [r for r in rows if r] or [[self.asked(f"nodules.{nid}")]]
            heading = f"{block.title} {index}:"
            first = ReportLine(spans=[_text(f"- {heading} "), *rows[0]])
            lines += mark_heading([first], heading, block.heading_marks)
            lines += [ReportLine(spans=[_text("o "), *r], indent=1) for r in rows[1:]]
        path = self.ctx.layout.conclusion.statement
        if lines and path and not any(v.benign for v in self.chosen(path)):
            self.said.add(path)  # the lesions themselves say that there are some
        if lines or not block.enabled:
            return lines
        if path is None:
            return []
        said = self.row([path])
        if not all(v.benign for v in self.chosen(path)):
            said += [_text(" "), self.asked(path)]
        ask = PACK_TEXT["ask"].format(label=_lower(block.title))
        line = ReportLine(spans=[_text(f"- {block.title}: "), *(said or [self.asked(path, ask)])])
        return mark_heading([line], f"{block.title}:", block.heading_marks)

    @staticmethod
    def custom(block: TemplateBlock) -> list[ReportLine]:
        """The physician's own text under its title."""
        text = [x for x in template_lines(block.text or "", block.text_format) if x.text.strip()]
        lines = [ReportLine(spans=[_text(f"- {block.title}:")]), *text]
        return mark_heading(lines, f"{block.title}:", block.heading_marks)

    def description(self) -> list[ReportLine]:
        lines: list[ReportLine] = []
        history = [s for p in self.ctx.layout.history(self.ctx.onto) if (s := self.found(p, True))]
        if history:
            spans = [_text(f"- {PACK_TEXT['history']}: "), *_joined(history, "; "), _text(".")]
            lines.append(ReportLine(spans=spans))
        for block in self.blocks():
            if block.type is BlockType.SECTION and block.id:
                lines += self.section(block.id, block)
            elif block.type is BlockType.LESIONS:
                lines += self.lesions(block)
            elif block.type is BlockType.CUSTOM and block.enabled:
                lines += self.custom(block)
        return lines

    def blocks(self) -> Iterator[TemplateBlock]:
        """The template's blocks, then what it does not list, so that no finding is lost."""
        yield from self.ctx.template.blocks
        listed = {b.id for b in self.ctx.template.blocks if b.type is BlockType.SECTION}
        for key, section in self.ctx.layout.sections.items():
            if key not in listed:
                yield TemplateBlock(
                    type=BlockType.SECTION, id=key, title=section.title, enabled=False
                )
        if not any(b.type is BlockType.LESIONS for b in self.ctx.template.blocks):
            yield TemplateBlock(type=BlockType.LESIONS, title=self.lesion_name, enabled=False)

    # -- conclusion --------------------------------------------------------------
    def category_text(self, code: str) -> str:
        """A category with the name the pack gives it ("PI-RADS 4")."""
        return self.ctx.layout.conclusion.category.format(name=self.ctx.name, code=code)

    def lesion_category(self, nid: int) -> tuple[str | None, SpanStatus]:
        """The physician's category once confirmed, else the computed one, else the dictated one."""
        st = self.ctx.fields.get(f"nodules.{nid}.{LESION_CATEGORY}")
        said = st.value if st and isinstance(st.value, str) else None
        if said and st and st.status is FieldStatus.CONFIRMED:
            return said, SpanStatus.CONFIRMED
        result = self.ctx.lesions.get(nid)
        return (result.category if result else None) or said, SpanStatus.SUGGESTED

    def rank(self, nid: int) -> int:
        """Highest category first; lesions without one last."""
        code = self.lesion_category(nid)[0]
        return -next((c.rank for c in self.ctx.onto.categories() if c.code == code), -1)

    def lesion_conclusion(self, index: int, nid: int) -> ReportLine:
        """One lesion: which one it is, and its category."""
        end, result = self.ctx.layout.conclusion, self.ctx.lesions.get(nid)
        which = [s for p in self.lesion_paths(nid, end.lesion) if (s := self.found(p))]
        spans = _joined([[_text(f"{self.lesion_name} {index}")], *which], ", ")
        path = f"nodules.{nid}.{LESION_CATEGORY}"
        code, status = self.lesion_category(nid)
        if not self.ctx.exam.applicable or not has_lesion_category(self.ctx.onto):
            return ReportLine(spans=[*spans, _text(".")])
        if code is None and result and result.complete:
            none = PACK_TEXT["not_categorized"].format(name=self.ctx.name)
            return ReportLine(spans=[*spans, _text(f": {none}.")])
        if code is None:
            ask = self.asked(path, PACK_TEXT["ask"].format(label=self.ctx.name))
            return ReportLine(spans=[*spans, _text(": "), ask, _text(".")])
        self.said.add(path)
        text, category = self.category_text(code), self.category(code)
        if not end.exam and category:  # label and management belong to the lesion
            text += f" ({_lower(category[0])}). {category[1]}"
        return ReportLine(
            spans=[
                *spans,
                _text(": "),
                ReportSpan(text=f"{text.rstrip(' .')}.", status=status, field=path),
            ]
        )

    def category(self, code: str) -> tuple[str, str] | None:
        """Label and management of a category."""
        found = next((c for c in self.ctx.onto.categories() if c.code == code), None)
        return (found.label, " ".join(found.management.split())) if found else None

    def no_lesion(self) -> list[ReportLine]:
        """The normal conclusion, or what stands in its way."""
        end, exam = self.ctx.layout.conclusion, self.ctx.exam
        path = end.statement
        if path is None:
            return []
        values = self.chosen(path)
        if not values:
            ask = PACK_TEXT["ask"].format(label=_lower(self.lesion_name))
            return [ReportLine(spans=[self.asked(path, ask)])]
        if not all(v.benign for v in values):
            return [ReportLine(spans=[*self.row([path]), _text(" "), self.asked(path)])]
        if not (exam.complete and exam.applicable):
            return [ReportLine(spans=self.row([path]))]
        text = self.ctx.template.phrases.get(NO_LESION_PHRASE) or end.none
        return [ReportLine(spans=[self.span(path, f"{_sentence(text)}.")])]

    def exam_conclusion(self) -> list[ReportLine]:
        """The category of the exam and its management."""
        end, exam = self.ctx.layout.conclusion, self.ctx.exam
        if not exam.applicable:
            text = PACK_TEXT["not_applicable"].format(name=self.ctx.name)
            return [ReportLine(spans=[_text(text)])]
        lines: list[ReportLine] = []
        if end.exam:
            said = self.value(EXAM_CATEGORY)
            # nothing computed: the dictated one, as a suggestion until it is confirmed
            code = exam.category or (said if isinstance(said, str) else None)
            if code is None:
                ask = PACK_TEXT["ask"].format(label=self.ctx.name)
                found = self.asked(EXAM_CATEGORY, ask)
            else:
                label = self.category(code)
                text = self.category_text(code)
                text += f" - {_lower(label[0])}." if label else "."
                mine = exam.category_source == "physician"
                status = SpanStatus.CONFIRMED if mine else SpanStatus.SUGGESTED
                found = ReportSpan(text=text, status=status, field=EXAM_CATEGORY)
                self.said.add(EXAM_CATEGORY)
            lines.append(ReportLine(spans=[_text(f"{PACK_TEXT['category']}: "), found]))
        if exam.management and (exam.category or not end.exam):
            text = f"{PACK_TEXT['management']}: {exam.management}"
            lines.append(ReportLine(spans=[ReportSpan(text=text, status=SpanStatus.SUGGESTED)]))
        return lines

    def conclusion(self) -> list[ReportLine]:
        """Lesions from the highest category on, the exam, then other abnormal organs."""
        numbered = sorted(enumerate(self.ctx.nodule_ids, 1), key=lambda item: self.rank(item[1]))
        lines = [self.lesion_conclusion(index, nid) for index, nid in numbered]
        lines = (lines or self.no_lesion()) + self.exam_conclusion()
        titles = {b.id: b.title for b in self.ctx.template.blocks if b.type is BlockType.SECTION}
        for key, section in self.ctx.layout.sections.items():
            if self.abnormal(section):
                spans = self.section_spans(section, None)
                title = titles.get(key, section.title)
                lines.append(ReportLine(spans=[_text(f"{title}: "), *spans]))
        if (
            other := self.row([OTHER_CONCLUSION])
            if OTHER_CONCLUSION in self.ctx.onto.fields
            else []
        ):
            lines.append(ReportLine(spans=other))
        return lines

    # -- document ----------------------------------------------------------------
    def technique(self) -> list[ReportLine]:
        """The template's text, then how this exam was done.

        The default text gives way to a dictated technique that contradicts it; a text the
        department wrote is kept, as the pack cannot know what it says.
        """
        template, layout = self.ctx.template, self.ctx.layout
        standard = template.technique == self.ctx.onto.standard.technique_default
        for path, instead in layout.technique_instead.items():
            if standard and self.holds(path, instead.values):
                said = _joined([s for p in layout.technique if (s := self.found(p))], ", ")
                return [ReportLine(spans=[_text(f"{instead.lead} "), *said, _text(".")])]
        lines = template_lines(template.technique, template.technique_format)
        said = self.row(layout.technique)
        return [*lines, *([ReportLine(spans=said)] if said else [])]

    def diagnosis(self) -> list[ReportLine]:
        """The clinical diagnosis of the order."""
        text = self.ctx.order.clinical_diagnosis.strip()
        label = self.ctx.onto.fields[CLINICAL_DIAGNOSIS].label
        ask = PACK_TEXT["ask"].format(label=_lower(label))
        status = SpanStatus.RECORD if text else SpanStatus.MISSING
        return [ReportLine(spans=[ReportSpan(text=text or ask, status=status)])]

    def document(self) -> ReportDocument:
        """The four sections; a hand-edited one is printed as it was edited."""
        edits, formats = self.ctx.section_edits, self.ctx.section_formats
        made = {
            "diagnosis": self.diagnosis(),
            "technique": self.technique(),
            "description": self.description(),
            "conclusion": self.conclusion(),
        }
        sections = [
            ReportSection(
                key=key,
                title=SECTION_TITLES[key],
                lines=edited_lines(edits[key], formats.get(key)) if key in edits else lines,
                edited=key in edits,
            )
            for key, lines in made.items()
        ]
        # a default inside a hand-edited section is no longer in use
        used = {s.default_key for sec in sections for line in sec.lines for s in line.spans}
        return ReportDocument(
            sections=sections, defaults_in_use=[k for k in self.defaults_in_use if k in used]
        )


def normal_with_lesion(ctx: PackReportContext) -> list[tuple[str, str, str]]:
    """(field, title, lesions) of every section said to be normal although a lesion lies in it."""
    builder, found = _Builder(ctx), []
    for section in ctx.layout.sections.values():
        here = builder.lesions_in(section).inside
        if here and not builder.abnormal(section):
            said = [f for f in builder.checked(section) if builder.chosen(f)]
            found += [(f, section.title, builder.lesion_names(here)) for f in said[:1]]
    return found


def render_pack_report(ctx: PackReportContext) -> tuple[ReportDocument, list[str]]:
    """The report, and the paths of the values it does not say."""
    builder = _Builder(ctx)
    document = builder.document()
    known = [p for p, st in ctx.fields.items() if st.value not in (None, "", [])]
    return document, [p for p in known if p not in builder.said]
