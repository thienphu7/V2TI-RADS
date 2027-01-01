"""Render the report body from effective findings and a template.

Every span records its provenance (confirmed, suggested from dictation, default phrase,
missing) so the editor can style it, while the print preview uses the same text.
Default phrases describe a normal finding the physician did not dictate; they stay marked
until confirmed, because "not mentioned" is not "normal".
"""

import re
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from app.domain.common.formatting import edited_lines, mark_heading, template_lines
from app.domain.common.text import clean_text, format_number
from app.forms.tirads import get_ontology
from app.messages.tirads import OPTION_LABELS
from app.messages.vi import SECTION_TITLES
from app.schemas.assessment import (
    NoduleAssessment,
    RecommendationAction,
    ReportDocument,
    ReportLine,
    ReportSection,
    ReportSpan,
    SpanStatus,
    TrStatus,
)
from app.schemas.findings import FieldState, FieldStatus, FieldValue
from app.schemas.formatting import MAX_INDENT, FormattedLine
from app.schemas.reports import Order, Patient
from app.schemas.templates import BlockType, ReportTemplate, TemplateBlock

DEFAULT_PHRASES: dict[str, str] = {
    "mobility": "Di động theo nhịp nuốt.",
    "parenchyma": "Nhu mô đồng nhất",
    "vascularity": "trên siêu âm Doppler màu thấy tưới máu mô tuyến bình thường",
    "lymph": "Hiện không thấy hạch bệnh lý.",
    "conclusion_normal": "Hiện chưa phát hiện bất thường trên siêu âm tuyến giáp.",
    "conclusion_lymph": "Không thấy hạch bất thường vùng cổ hai bên.",
    "postop_bed": "Không thấy khối bất thường tại vùng giường tuyến giáp.",
}
DEFAULT_LABELS: dict[str, str] = {
    "mobility": "di động theo nhịp nuốt",
    "parenchyma": "nhu mô đồng nhất",
    "vascularity": "tưới máu bình thường",
    "lymph.right": "hạch cổ phải",
    "lymph.left": "hạch cổ trái",
    "conclusion_normal": "kết luận bình thường",
    "conclusion_lymph": "kết luận hạch",
    "postop_bed": "giường tuyến giáp",
}


def section_default_key(block: TemplateBlock) -> str:
    """Default-phrase key of a section block, as confirmed and listed in reminders."""
    return f"section.{block.id}"


def default_labels(template: ReportTemplate) -> dict[str, str]:
    """Names of the default phrases a template can print, for reminders and the audit log."""
    sections = {
        section_default_key(b): b.title.lower()
        for b in template.blocks
        if b.type is BlockType.SECTION
    }
    return {**DEFAULT_LABELS, **sections}


# Report phrases per value come from the ontology (`report` in the pack's ontology.yaml).
_ONTOLOGY = get_ontology()
_LOBE_TEXT = _ONTOLOGY.report_phrases("nodule.lobe")
_COMPOSITION_TEXT = _ONTOLOGY.report_phrases("nodule.composition")
_PREDOMINANT_TEXT = _ONTOLOGY.report_phrases("nodule.predominant")
_ECHO_TEXT = _ONTOLOGY.report_phrases("nodule.echogenicity")
_MARGIN_TEXT = _ONTOLOGY.report_phrases("nodule.margin")
_SHAPE_TEXT = _ONTOLOGY.report_phrases("nodule.shape")
_FOCI_TEXT = _ONTOLOGY.report_phrases("nodule.echogenic_foci")
_PARENCHYMA_TEXT = _ONTOLOGY.report_phrases("gland.echotexture")
_VASCULARITY_TEXT = _ONTOLOGY.report_phrases("gland.vascularity")
_DEFINITION_TEXT = _ONTOLOGY.report_phrases("nodule.definition")
_NON_MASS_TEXT = _ONTOLOGY.report_phrases("nodule.kind")
_EXEMPT = _ONTOLOGY.scoring.exempt_compositions.values
# Nodules with the same values here are written as one sentence ("các nhân ..., kích thước
# ~ a; ~ b"); the TI-RADS level follows from these values, so a group shares one level.
_GROUP_KEYS = (
    "segment",
    "detail",
    "composition",
    "predominant",
    "echogenicity",
    "shape",
    "margin",
    "definition",
    "echogenic_foci",
    "other_description",
)
# lymph impressions that call for node FNA
_LYMPH_FNA = _ONTOLOGY.flagged("lymph.status", "fna")
_HISTORY_ITEMS = (
    ("personal_thyroid_cancer", "Tiền sử bản thân bị ung thư tuyến giáp"),
    ("family_thyroid_cancer", "Tiền sử gia đình bị ung thư tuyến giáp"),
    ("radiation_exposure", "Tiền sử phơi nhiễm phóng xạ (chụp XQ, CT, PET-CT, xạ trị)"),
)
# Conclusion lines are comma-separated when dictated line by line; unpunctuated ASR text is cut
# before each finding, and before "hạch" only right after a TI-RADS number ("tirads 4 hạch ...").
_IMPRESSION_SPLIT = re.compile(r"\s*[,;]\s*|\s+(?=(?:nhân|nốt|nang|nhu mô)\b)|(?<=\d)\s+(?=hạch\b)")
_COVERED = re.compile(r"\b(nhân|nốt|nang|nhu mô|tirads|bình thường)\b")
# the clause does not plainly state the lymph node impression it mentions
_HEDGED = re.compile(r"\b(không|chưa|ít|phân biệt|loại trừ|hoặc|hay)\b")

_STATUS_MAP = {
    FieldStatus.CONFIRMED: SpanStatus.CONFIRMED,
    FieldStatus.SUGGESTED: SpanStatus.SUGGESTED,
    FieldStatus.MISSING: SpanStatus.MISSING,
    FieldStatus.UNKNOWN: SpanStatus.MISSING,
}


@dataclass(frozen=True)
class ReportContext:
    """Everything the renderer needs; all derived, nothing stored."""

    template: ReportTemplate
    patient: Patient
    order: Order
    fields: Mapping[str, FieldState]
    nodule_ids: Sequence[int]
    assessments: Mapping[int, NoduleAssessment]
    section_edits: Mapping[str, str] = field(default_factory=dict)
    section_formats: Mapping[str, Sequence[FormattedLine]] = field(default_factory=dict)
    confirmed_defaults: Collection[str] = ()
    # a report signed before volumes were dictated prints the volume the app computed then
    computed_volumes: bool = False
    # reports signed before the impression was printed after a lymph node's description
    omit_lymph_impression: bool = False


def volume_path(size_path: str) -> str:
    """Where the dictated volume of a lobe or nodule size is kept."""
    if size_path.endswith(".size"):
        return size_path.removesuffix(".size") + ".volume"
    return f"{size_path}_volume"


def lobe_volume_ml(dims: Mapping[str, float | None]) -> float | None:
    """Ellipsoid volume (L x W x AP x 0.524) in ml.

    Printed only on reports signed before volumes were dictated (``computed_volumes``).
    """
    values = [dims.get(k) for k in ("length_mm", "width_mm", "ap_mm")]
    if any(v is None for v in values):
        return None
    length, width, ap = (float(v) for v in values if v is not None)
    return length * width * ap * 0.524 / 1000


def dims_list(value: FieldValue) -> list[float]:
    """Dimensions present in a dims value, in order."""
    if not isinstance(value, dict):
        return []
    return [float(v) for k in ("length_mm", "width_mm", "ap_mm") if (v := value.get(k)) is not None]


class _Builder:
    def __init__(self, ctx: ReportContext) -> None:
        self.ctx = ctx
        self.defaults_in_use: list[str] = []
        self.phrases = {**DEFAULT_PHRASES, **ctx.template.phrases}

    # -- spans -----------------------------------------------------------------
    def state(self, path: str) -> FieldState | None:
        return self.ctx.fields.get(path)

    def value(self, path: str) -> FieldValue:
        st = self.state(path)
        return st.value if st else None

    def span(self, path: str, text: str) -> ReportSpan:
        st = self.state(path)
        status = _STATUS_MAP[st.status] if st else SpanStatus.MISSING
        return ReportSpan(text=text, status=status, field=path)

    def missing(self, path: str, label: str) -> ReportSpan:
        return ReportSpan(text=f"[{label}?]", status=SpanStatus.MISSING, field=path)

    def default(self, key: str, phrase_key: str) -> ReportSpan:
        confirmed = key in self.ctx.confirmed_defaults
        if not confirmed and key not in self.defaults_in_use:
            self.defaults_in_use.append(key)
        status = SpanStatus.DEFAULT_CONFIRMED if confirmed else SpanStatus.DEFAULT
        return ReportSpan(text=self.phrases[phrase_key], status=status, default_key=key)

    @staticmethod
    def text(text: str) -> ReportSpan:
        return ReportSpan(text=text)

    def choice(self, path: str, table: Mapping[str, str], label: str) -> ReportSpan:
        v = self.value(path)
        if isinstance(v, str) and v in table:
            return self.span(path, table[v])
        return self.missing(path, label)

    # -- description -----------------------------------------------------------
    def description(self) -> list[ReportLine]:
        lines: list[ReportLine] = []
        for block in self.ctx.template.blocks:
            if block.enabled:
                lines.extend(
                    mark_heading(self.block(block), f"{block.title}:", block.heading_marks)
                )
        return lines

    def block(self, block: TemplateBlock) -> list[ReportLine]:
        if block.type is BlockType.HISTORY:
            return self.history()
        if block.type is BlockType.LOBE and block.side in ("right", "left"):
            return self.lobe(block.side, block.title)
        if block.type is BlockType.ISTHMUS:
            return self.isthmus(block.title)
        if block.type is BlockType.UNLOCATED_NODULES:
            return self.unlocated(block.title)
        if block.type is BlockType.LYMPH_NODES:
            return self.lymph(block.title)
        if block.type is BlockType.COMPARISON:
            return self.comparison(block.title)
        if block.type is BlockType.POSTOP:
            return self.postop(block.title)
        if block.type is BlockType.CUSTOM:
            return self.custom(block)
        if block.type is BlockType.SECTION:
            return self.organ_section(block)
        return []

    def history(self) -> list[ReportLine]:
        h = self.ctx.patient.history
        lines = []
        for attr, label in _HISTORY_ITEMS:
            v: bool | None = getattr(h, attr)
            path = f"history.{attr}"  # lets the physician answer it from the report
            answer = (
                ReportSpan(text="Có" if v else "Không", status=SpanStatus.RECORD, field=path)
                if v is not None
                else ReportSpan(text="[chưa ghi nhận]", status=SpanStatus.MISSING, field=path)
            )
            lines.append(ReportLine(spans=[self.text(f"- {label}: "), answer]))
        diseases = h.thyroid_diseases
        label = "- Tiền sử bệnh lý nội khoa tuyến giáp: "
        path = "history.thyroid_diseases"
        if diseases is None:
            answer = ReportSpan(text="[chưa ghi nhận]", status=SpanStatus.MISSING, field=path)
        else:
            answer = ReportSpan(
                text="Có" if diseases else "Không", status=SpanStatus.RECORD, field=path
            )
        lines.append(ReportLine(spans=[self.text(label), answer]))
        for d in diseases or []:
            lines.append(
                ReportLine(spans=[ReportSpan(text=f"o {d}", status=SpanStatus.RECORD)], indent=1)
            )
        return lines

    def nodules_in(self, lobe: str | None) -> list[int]:
        return [nid for nid in self.ctx.nodule_ids if self.value(f"nodules.{nid}.lobe") == lobe]

    def removed_lobe(self, side: str) -> bool:
        proc = self.value("postop.procedure")
        return proc == "total" or proc == f"{side}_lobectomy"

    def dims_spans(self, path: str, label: str, with_volume: bool = True) -> list[ReportSpan]:
        dims = dims_list(self.value(path))
        if not dims:
            return [self.missing(path, label)]
        text = " x ".join(format_number(d) for d in dims) + " mm"
        v = self.value(path)
        if self.ctx.computed_volumes:
            vol = lobe_volume_ml(v) if with_volume and isinstance(v, dict) else None
            if vol is not None and vol >= 0.005:  # "~ 0.00 ml" says nothing; leave it out
                text += f" ~ {vol:.2f} ml" if vol < 1 else f" ~ {vol:.1f} ml"
            return [self.span(path, text)]
        # the volume is printed only as the physician dictated it from the machine
        vpath = volume_path(path)
        ml = self.value(vpath)
        if not isinstance(ml, int | float) or isinstance(ml, bool):
            return [self.span(path, text)]
        volume = self.span(vpath, f"{format_number(ml)} ml")
        return [self.span(path, text), self.text(" ~ "), volume]

    def parenchyma(self) -> list[ReportSpan]:
        texture = self.value("gland.echotexture")
        if not isinstance(texture, str):
            return [self.default("parenchyma", "parenchyma")]
        return [self.text("Nhu mô "), self.span("gland.echotexture", _PARENCHYMA_TEXT[texture])]

    def vascularity(self) -> ReportSpan:
        v = self.value("gland.vascularity")
        if isinstance(v, str):
            return self.span(
                "gland.vascularity", f"trên siêu âm Doppler màu thấy {_VASCULARITY_TEXT[v]}"
            )
        return self.default("vascularity", "vascularity")

    def lobe(self, side: str, title: str) -> list[ReportLine]:
        lines = [ReportLine(spans=[self.text(f"- {title}:")])]
        if self.removed_lobe(side):
            lines.append(
                ReportLine(
                    spans=[self.span("postop.procedure", "o Đã phẫu thuật cắt bỏ.")], indent=1
                )
            )
            return lines
        path = f"gland.{side}_lobe"
        mobility = (
            self.span("gland.mobility", "Di động theo nhịp nuốt.")
            if self.value("gland.mobility")
            else self.default("mobility", "mobility")
        )
        lines.append(
            ReportLine(
                spans=[
                    self.text("o Kích thước ~ "),
                    *self.dims_spans(path, "kích thước thùy"),
                    self.text(". "),
                    mobility,
                ],
                indent=1,
            )
        )
        spans = [
            self.text("o "),
            *self.parenchyma(),
            self.text(", "),
            self.vascularity(),
            self.text("."),
        ]
        for group in self.groups(self.nodules_in(side)):
            spans += [self.text(" "), *self.item_sentence(group)]
        lines.append(ReportLine(spans=spans, indent=1))
        return lines

    def isthmus(self, title: str) -> list[ReportLine]:
        # department convention: only the measurement, no normal / thick / thin grade, and no
        # default sentence when the isthmus was not dictated
        thick = self.value("gland.isthmus_thickness_mm")
        first: list[ReportSpan] = []
        if isinstance(thick, int | float):
            text = f"Bề dày eo tuyến ~ {format_number(float(thick))} mm"
            first = [self.span("gland.isthmus_thickness_mm", text), self.text(", ")]
        lead = "nhu mô" if first else "Nhu mô"
        par = self.parenchyma()
        if par and par[0].default_key == "parenchyma":
            par = (
                [self.text(f"{lead} đồng nhất")]
                if par[0].status is SpanStatus.DEFAULT_CONFIRMED
                else [
                    ReportSpan(
                        text=f"{lead} đồng nhất", status=par[0].status, default_key="parenchyma"
                    )
                ]
            )
        else:
            par = [self.text(f"{lead} "), *par[1:]]
        spans = [self.text("o "), *first, *par, self.text(".")]
        for group in self.groups(self.nodules_in("isthmus")):
            spans += [self.text(" "), *self.item_sentence(group)]
        return [ReportLine(spans=[self.text(f"- {title}:")]), ReportLine(spans=spans, indent=1)]

    def unlocated(self, title: str) -> list[ReportLine]:
        ids = self.nodules_in(None)
        if not ids:
            return []
        lines = [ReportLine(spans=[self.text(f"- {title}:")])]
        for group in self.groups(ids):
            lines.append(ReportLine(spans=[self.text("o "), *self.item_sentence(group)], indent=1))
        return lines

    def is_non_mass(self, nid: int) -> bool:
        a = self.ctx.assessments.get(nid)
        return a is not None and a.tr_status is TrStatus.NOT_SCORED

    def groups(self, ids: list[int]) -> list[list[int]]:
        """Nodules with identical descriptions, in order of first mention."""
        out: dict[str, list[int]] = {}
        for nid in ids:
            if self.is_non_mass(nid):
                key = f"non_mass:{nid}"
            else:
                key = repr([self.value(f"nodules.{nid}.{k}") for k in _GROUP_KEYS])
            out.setdefault(key, []).append(nid)
        return list(out.values())

    def item_sentence(self, nids: list[int]) -> list[ReportSpan]:
        if self.is_non_mass(nids[0]):
            return self.non_mass_sentence(nids[0])
        return self.nodule_sentence(nids)

    def location(self, p: str) -> list[ReportSpan]:
        spans: list[ReportSpan] = []
        seg = self.value(p + "segment")
        if isinstance(seg, str):
            spans += [
                self.span(p + "segment", OPTION_LABELS["nodule.segment"][seg].lower()),
                self.text(" "),
            ]
        detail = self.value(p + "detail")
        if isinstance(detail, str) and detail:
            spans += [self.span(p + "detail", detail), self.text(" ")]
        return spans

    def sizes(self, nids: list[int]) -> list[ReportSpan]:
        spans: list[ReportSpan] = []
        for i, nid in enumerate(nids):
            path = f"nodules.{nid}.size"
            if len(nids) == 1 and len(dims_list(self.value(path))) == 1:
                return [self.text(", đường kính ~ "), *self.dims_spans(path, "kích thước", False)]
            spans.append(self.text(", kích thước ~ " if i == 0 else "; ~ "))
            spans += self.dims_spans(path, "kích thước")
        return spans

    def nodule_sentence(self, nids: list[int]) -> list[ReportSpan]:
        nid = nids[0]
        p = f"nodules.{nid}."
        many = len(nids) > 1
        a = self.ctx.assessments.get(nid)
        defaulted = set(a.defaulted_features) if a else set()
        comp = self.value(p + "composition")
        exempt = comp in _EXEMPT
        spans = [self.text("Nhu mô ")]
        if not many:  # department form: a group of nodules is written without a location
            spans += self.location(p)
        article = "có các " if many else "có "
        echo = self.value(p + "echogenicity")
        if comp == "cystic":
            spans += [self.text(article), self.span(p + "composition", "nang")]
            if isinstance(echo, str) and echo != "anechoic":
                spans += [self.text(" "), self.span(p + "echogenicity", _ECHO_TEXT[echo])]
        else:
            spans += [
                self.text(f"{article}nhân "),
                self.choice(p + "composition", _COMPOSITION_TEXT, "thành phần"),
            ]
            pred = self.value(p + "predominant")
            if comp == "mixed_cystic_solid" and isinstance(pred, str):
                spans += [self.text(", "), self.span(p + "predominant", _PREDOMINANT_TEXT[pred])]
            if "echogenicity" not in defaulted and (not exempt or echo is not None):
                spans += [self.text(" "), self.choice(p + "echogenicity", _ECHO_TEXT, "hồi âm")]
        if not exempt:
            if "margin" not in defaulted:
                spans += [self.text(", "), self.choice(p + "margin", _MARGIN_TEXT, "bờ")]
            definition = self.value(p + "definition")
            if isinstance(definition, str):
                spans += [
                    self.text(", "),
                    self.span(p + "definition", _DEFINITION_TEXT[definition]),
                ]
            if "shape" not in defaulted:
                spans += [self.text(", "), self.choice(p + "shape", _SHAPE_TEXT, "hình dạng")]
            if "echogenic_foci" not in defaulted:
                spans += [self.text(", bên trong "), *self.foci(p + "echogenic_foci")]
        spans += self.sizes(nids)
        other = self.value(p + "other_description")
        if isinstance(other, str) and other:
            spans += [self.text(", "), self.span(p + "other_description", other)]
        spans += [self.text(" "), self.tirads_span(nid), self.text(".")]
        return spans

    def non_mass_sentence(self, nid: int) -> list[ReportSpan]:
        """Department wording; a non-mass lesion never carries a TI-RADS level."""
        p = f"nodules.{nid}."
        spans = [self.text("Nhu mô "), *self.location(p), self.text("có ")]
        spans.append(self.choice(p + "kind", _NON_MASS_TEXT, "loại tổn thương"))
        spans += [self.text(", "), self.choice(p + "margin", _MARGIN_TEXT, "bờ")]
        spans += [self.text(", "), self.choice(p + "definition", _DEFINITION_TEXT, "giới hạn")]
        spans += [*self.sizes([nid]), self.text(".")]
        return spans

    def foci(self, path: str) -> list[ReportSpan]:
        v = self.value(path)
        if not isinstance(v, list) or not v:
            return [self.missing(path, "vôi hóa")]
        text = " và ".join(_FOCI_TEXT.get(item, item) for item in v)
        return [self.span(path, text)]

    def tirads_span(self, nid: int) -> ReportSpan:
        a = self.ctx.assessments.get(nid)
        path = f"nodules.{nid}.tirads"
        if a is None or a.tr_level is None or a.tr_status is not TrStatus.COMPLETE:
            return ReportSpan(
                text="(ACR-TIRADS: chưa đủ dữ liệu)", status=SpanStatus.MISSING, field=path
            )
        prefix = f"nodules.{nid}."
        statuses = [
            s.status
            for k, s in self.ctx.fields.items()
            if k.startswith(prefix) and s.status is not FieldStatus.MISSING
        ]
        status = SpanStatus.SUGGESTED if FieldStatus.SUGGESTED in statuses else SpanStatus.CONFIRMED
        return ReportSpan(text=f"(ACR-TIRADS {a.tr_level[2:]})", status=status, field=path)

    def lymph(self, title: str) -> list[ReportLine]:
        lines = [ReportLine(spans=[self.text(f"- {title}:")])]
        for side, word in (("right", "phải"), ("left", "trái")):
            lines.append(
                ReportLine(
                    spans=[self.text(f"o Hạch cổ {word}: "), *self.lymph_side(side)], indent=1
                )
            )
        unsided = self.value("lymph.unsided.description")
        if isinstance(unsided, str) and unsided:
            lines.append(
                ReportLine(
                    spans=[
                        self.text("o Hạch cổ: "),
                        self.span("lymph.unsided.description", _sentence(unsided)),
                    ],
                    indent=1,
                )
            )
        return lines

    def lymph_side(self, side: str) -> list[ReportSpan]:
        status = self.value(f"lymph.{side}.status")
        desc = self.value(f"lymph.{side}.description")
        if isinstance(desc, str) and desc and status != "normal":
            spans = [self.span(f"lymph.{side}.description", _sentence(desc))]
            if (
                isinstance(status, str)
                and not self.ctx.omit_lymph_impression
                and not _states_impression(desc, status)
            ):
                label = OPTION_LABELS["lymph.status"][status]
                spans += [self.text(" "), self.span(f"lymph.{side}.status", _sentence(label))]
            return spans
        if status == "normal":
            return [self.span(f"lymph.{side}.status", self.phrases["lymph"])]
        if isinstance(status, str):
            label = OPTION_LABELS["lymph.status"][status]
            return [self.span(f"lymph.{side}.status", _sentence(label))]
        return [self.default(f"lymph.{side}", "lymph")]

    def comparison(self, title: str) -> list[ReportLine]:
        v = self.value("comparison")
        span = (
            self.span("comparison", _sentence(v))
            if isinstance(v, str) and v
            else self.missing("comparison", "so sánh với lần trước")
        )
        return [ReportLine(spans=[self.text(f"- {title}: "), span])]

    def postop(self, title: str) -> list[ReportLine]:
        proc = self.value("postop.procedure")
        first = (
            self.span(
                "postop.procedure",
                OPTION_LABELS["postop.procedure"][proc] + " tuyến giáp"
                if proc == "total"
                else OPTION_LABELS["postop.procedure"][proc],
            )
            if isinstance(proc, str)
            else self.missing("postop.procedure", "loại phẫu thuật")
        )
        lines = [ReportLine(spans=[self.text(f"- {title}: "), first])]
        remnant = self.value("postop.remnant")
        if isinstance(remnant, str):
            lines.append(
                ReportLine(
                    spans=[
                        self.text("o Mô giáp còn lại: "),
                        self.span("postop.remnant", "không còn" if remnant == "none" else "còn"),
                    ],
                    indent=1,
                )
            )
        bed = self.value("postop.bed")
        bed_span = (
            self.span("postop.bed", _sentence(bed))
            if isinstance(bed, str) and bed
            else self.default("postop_bed", "postop_bed")
        )
        lines.append(
            ReportLine(spans=[self.text("o Vùng giường tuyến giáp: "), bed_span], indent=1)
        )
        return lines

    def custom(self, block: TemplateBlock) -> list[ReportLine]:
        lines = [ReportLine(spans=[self.text(f"- {block.title}:")])]
        if not block.text_format:
            for raw in (block.text or "").splitlines():
                if raw.strip():
                    lines.append(ReportLine(spans=[self.text(f"o {raw.strip()}")], indent=1))
            return lines
        for line in template_lines(block.text or "", block.text_format):
            if line.text.strip():
                spans = line.spans if line.marker else [self.text("o "), *line.spans]
                indent = min(line.indent + 1, MAX_INDENT)
                lines.append(line.model_copy(update={"spans": spans, "indent": indent}))
        return lines

    def organ_section(self, block: TemplateBlock) -> list[ReportLine]:
        """An organ section: what was dictated for it, else its default phrase (marked)."""
        spans: list[ReportSpan] = []
        for path in block.fields:
            text = _field_text(self.value(path))
            if text:
                if spans:
                    spans.append(self.text(" "))
                spans.append(self.span(path, _sentence(text)))
        if not spans:
            key = section_default_key(block)
            if key not in self.phrases and block.default_phrase:
                self.phrases[key] = block.default_phrase
            if key in self.phrases:
                spans = [self.default(key, key)]
            else:
                spans = [
                    self.missing(block.fields[0] if block.fields else key, block.title.lower())
                ]
        return [ReportLine(spans=[self.text(f"- {block.title}: "), *spans])]

    # -- conclusion ------------------------------------------------------------
    def conclusion(self) -> list[ReportLine]:
        lines: list[ReportLine] = []
        texture = self.value("gland.echotexture")
        abnormal_par = texture in ("hypo_heterogeneous", "heterogeneous")
        if isinstance(texture, str) and abnormal_par:
            lines.append(
                ReportLine(
                    spans=[
                        self.text("Hình ảnh nhu mô tuyến giáp "),
                        self.span("gland.echotexture", _PARENCHYMA_TEXT[texture]),
                        self.text("."),
                    ]
                )
            )
        comparison = self.value("comparison")
        scored = [nid for nid in self.ctx.nodule_ids if not self.is_non_mass(nid)]
        for i, group in enumerate(self.conclusion_groups(scored)):
            spans = self.nodule_conclusion(group)
            if i == 0 and isinstance(comparison, str) and comparison:
                spans[-1:] = [
                    self.text(" – "),  # noqa: RUF001 (en dash as in reference reports)
                    self.span("comparison", comparison),
                    self.text(" so với kết quả cũ."),
                ]
            lines.append(ReportLine(spans=spans))
        proc = self.value("postop.procedure")
        if isinstance(proc, str):
            lines.append(
                ReportLine(
                    spans=[
                        self.text("Hình ảnh sau phẫu thuật "),
                        self.span(
                            "postop.procedure", OPTION_LABELS["postop.procedure"][proc].lower()
                        ),
                        self.text(" tuyến giáp."),
                    ]
                )
            )
        if not scored and not abnormal_par and not isinstance(proc, str):
            lines.append(ReportLine(spans=[self.default("conclusion_normal", "conclusion_normal")]))
        lines.extend(self.lymph_conclusion())
        lines.extend(self.recommendations())
        return lines

    def nodule_noun(self, nid: int) -> tuple[str, str]:
        """Conclusion name of a nodule and the field it comes from."""
        p = f"nodules.{nid}."
        comp = self.value(p + "composition")
        if comp == "cystic":
            return "nang", p + "composition"
        if comp == "spongiform":
            return "nhân dạng bọt biển", p + "composition"
        if comp == "mixed_cystic_solid":
            mostly_cystic = self.value(p + "predominant") == "cystic"
            return ("nang hỗn hợp" if mostly_cystic else "nhân hỗn hợp"), p + "composition"
        echo = self.value(p + "echogenicity")
        if isinstance(echo, str):
            return f"nhân {_ECHO_TEXT[echo]}", p + "echogenicity"
        return "nhân", p + "composition"

    def conclusion_groups(self, ids: list[int]) -> list[list[int]]:
        """One line per (name, TI-RADS level), highest level first; every nodule is kept."""
        out: dict[tuple[str, str | None], list[int]] = {}
        for nid in ids:
            a = self.ctx.assessments.get(nid)
            level = a.tr_level if a and a.tr_status is TrStatus.COMPLETE else None
            out.setdefault((self.nodule_noun(nid)[0], level), []).append(nid)

        def rank(item: tuple[tuple[str, str | None], list[int]]) -> int:
            level = item[0][1]
            return -int(level[2:]) if level else 0

        return [group for _, group in sorted(out.items(), key=rank)]

    def lobes_text(self, nids: list[int]) -> tuple[str, str | None]:
        lobes = {v for nid in nids if isinstance(v := self.value(f"nodules.{nid}.lobe"), str)}
        sides = [s for s in ("right", "left") if s in lobes]
        words = ["hai thùy"] if len(sides) == 2 else [_LOBE_TEXT[s] for s in sides]
        if "isthmus" in lobes:
            words.append("eo")
        source = next(
            (f"nodules.{nid}.lobe" for nid in nids if self.value(f"nodules.{nid}.lobe")), None
        )
        return " và ".join(words), source

    def nodule_conclusion(self, nids: list[int]) -> list[ReportSpan]:
        noun, source = self.nodule_noun(nids[0])
        spans = [self.text("Hình ảnh "), self.span(source, noun)]
        where, lobe_path = self.lobes_text(nids)
        if where and lobe_path:
            spans += [self.text(" "), self.span(lobe_path, where)]
        spans += [self.text(" tuyến giáp "), self.tirads_span(nids[0]), self.text(".")]
        return spans

    def lymph_conclusion(self) -> list[ReportLine]:
        extra = self.impression_lines()
        lymph_lines = [line for line in extra if "hạch" in line]
        other = [line for line in extra if "hạch" not in line]
        lines = [ReportLine(spans=[self.span("impression", _sentence(t))]) for t in other]
        abnormal = [
            s for s in ("right", "left") if self.value(f"lymph.{s}.status") not in (None, "normal")
        ]
        if lymph_lines:
            lines += [
                ReportLine(spans=[self.span("impression", _sentence(t))]) for t in lymph_lines
            ]
        elif abnormal:
            for side in abnormal:
                word = "phải" if side == "right" else "trái"
                lines.append(
                    ReportLine(spans=[self.text(f"Hạch cổ {word}: "), *self.lymph_side(side)])
                )
        else:
            both_normal = all(
                self.value(f"lymph.{s}.status") == "normal" for s in ("right", "left")
            )
            if both_normal:
                lines.append(
                    ReportLine(
                        spans=[self.span("lymph.right.status", self.phrases["conclusion_lymph"])]
                    )
                )
            else:
                lines.append(
                    ReportLine(spans=[self.default("conclusion_lymph", "conclusion_lymph")])
                )
        return lines

    def impression_lines(self) -> list[str]:
        """Physician's own conclusion lines that structured findings do not already cover."""
        v = self.value("impression")
        if not isinstance(v, str):
            return []
        parts = [p.strip() for p in _IMPRESSION_SPLIT.split(v) if p and p.strip()]
        return [p for p in parts if not _COVERED.search(p)]

    def recommendations(self) -> list[ReportLine]:
        """Department wording: one FNA line and one follow-up line, per-nodule thresholds."""
        fna: list[ReportSpan] = []
        follow: list[ReportSpan] = []
        for nid in self.ctx.nodule_ids:
            a = self.ctx.assessments.get(nid)
            if a is None or a.recommendation.action not in (
                RecommendationAction.FNA,
                RecommendationAction.FOLLOW_UP,
            ):
                continue
            lobe = self.value(f"nodules.{nid}.lobe")
            where = f" {_LOBE_TEXT[lobe]}" if isinstance(lobe, str) else ""
            # department FNA rules apply whatever the size, which may not be dictated yet
            size = (
                f", {format_number(a.max_dimension_mm)} mm"
                if a.max_dimension_mm is not None
                else ""
            )
            item = f"nốt{where} ({a.tr_level}{size})"
            target = fna
            if a.recommendation.action is RecommendationAction.FOLLOW_UP:
                target = follow
                if a.recommendation.schedule:
                    item += f", lịch ACR: {a.recommendation.schedule}"
            if target:
                target.append(self.text("; "))
            target.append(
                ReportSpan(text=item, status=SpanStatus.SUGGESTED, field=f"nodules.{nid}.tirads")
            )
        for side, word in (("right", "phải"), ("left", "trái")):
            if self.value(f"lymph.{side}.status") in _LYMPH_FNA:
                if fna:
                    fna.append(self.text("; "))
                fna.append(self.span(f"lymph.{side}.status", f"hạch cổ {word}"))
        lines = []
        if fna:
            spans = [self.text("Khuyến nghị: Nên phối hợp thêm FNA "), *fna, self.text(".")]
            lines.append(ReportLine(spans=spans))
        if follow:
            spans = [self.text("Khuyến nghị: Kiểm tra định kỳ "), *follow, self.text(".")]
            lines.append(ReportLine(spans=spans))
        return lines

    # -- sections --------------------------------------------------------------
    def section(self, key: str, lines: list[ReportLine]) -> ReportSection:
        edited = self.ctx.section_edits.get(key)
        if edited is not None:
            lines = edited_lines(edited, self.ctx.section_formats.get(key))
        return ReportSection(
            key=key, title=SECTION_TITLES[key], lines=lines, edited=edited is not None
        )

    def document(self) -> ReportDocument:
        diag = self.ctx.order.clinical_diagnosis.strip()
        diagnosis = [
            ReportLine(
                spans=[
                    ReportSpan(text=diag, status=SpanStatus.RECORD)
                    if diag
                    else ReportSpan(text="[chưa có chẩn đoán]", status=SpanStatus.MISSING)
                ]
            )
        ]
        tpl = self.ctx.template
        technique = template_lines(tpl.technique, tpl.technique_format)
        sections = [
            self.section("diagnosis", diagnosis),
            self.section("technique", technique),
            self.section("description", self.description()),
            self.section("conclusion", self.conclusion()),
        ]
        # defaults inside a hand-edited section are no longer in use
        used = [k for k in self.defaults_in_use if not self._only_in_edited(k, sections)]
        return ReportDocument(sections=sections, defaults_in_use=used)

    def _only_in_edited(self, key: str, sections: list[ReportSection]) -> bool:
        for s in sections:
            if s.edited:
                continue
            if any(sp.default_key == key for line in s.lines for sp in line.spans):
                return False
        return True


def _field_text(value: FieldValue) -> str:
    """Dictated text of a section field; a list is joined, other kinds print as written."""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        return ", ".join(str(v).strip() for v in value if str(v).strip())
    if isinstance(value, bool) or value is None or isinstance(value, dict):
        return ""
    return format_number(value)


def _states_impression(description: str, status: str) -> bool:
    """The description already gives this lymph node impression in the physician's words.

    A clause that denies the phrase or weighs it against another does not count: printing the
    impression twice is harmless, losing it is not.
    """

    def normalized(text: str) -> str:
        return re.sub(r"\s*/\s*", " / ", " ".join(clean_text(text).split()))

    said = get_ontology().field("lymph.status").values[status].say
    phrases = [normalized(p) for p in (*said, OPTION_LABELS["lymph.status"][status])]
    return any(
        phrase in clause and not _HEDGED.search(clause.replace(phrase, " "))
        for clause in re.split(r"[,.;:]", normalized(description))
        for phrase in phrases
    )


def _sentence(text: str) -> str:
    text = text.strip().rstrip(".")
    return (text[:1].upper() + text[1:] + ".") if text else ""


def render_report(ctx: ReportContext) -> ReportDocument:
    """Build the four report sections for the editor and the print preview."""
    return _Builder(ctx).document()
