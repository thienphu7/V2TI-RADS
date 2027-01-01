"""Render a Lung-RADS (low-dose chest CT screening) report body from field values.

The Lung-RADS counterpart of ``render.py``: the same input type (``FieldState`` per path), the
same output (``ReportDocument`` with provenance on every span) and the same rules about
defaults. A default phrase describes a normal finding the physician did not dictate and stays
marked until confirmed, because "not mentioned" is not "normal".

Wording, block order and labels follow the department's three sample reports and its
Vietnamese form (docs/lungrads-report.md). This module only writes text. The Lung-RADS
category is either the physician's (``impression.category``) or the engine's suggestion passed
in ``LungRadsSuggestion``; the physician's choice is the one printed, as for TI-RADS.

Two rules hold for every field (tests/unit/domain/lungrads/test_report_completeness.py): an
abnormal value never prints the normal sentence of its organ, and a value that is not printed is
returned by ``unprinted_fields`` so that a reminder names it.

Field paths follow the pack ontology (data/forms/lungrads-*/ontology.yaml): ``exam.*``,
``lungs.*``, ``airway.*``, ``cyst.*``, the organ groups, and ``nodules.<id>.<field>`` for
each nodule.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.domain.common.formatting import edited_lines, mark_heading, template_lines
from app.domain.common.text import format_number
from app.domain.lungrads.dates import printed_date
from app.domain.lungrads.template import (
    LungBlockType,
    LungReportTemplate,
    LungTemplateBlock,
)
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
from app.schemas.reports import Order

# Default sentences: fragments without the final period, written after the block's label
# ("Màng phổi: không thấy ...") or capitalised when the block prints no label.
DEFAULT_PHRASES: dict[str, str] = {
    "comparison_none": "So sánh với phim chụp trước: không",
    "lungs_normal": (
        "Hai phổi và đường dẫn khí bình thường, không thấy tổn thương dạng khối, nốt hay đông "
        "đặc trên phim"
    ),
    "lungs_rest": "Nhu mô phổi còn lại: không thấy nốt, khối, đông đặc hay dạng hang",
    "airway": "Đường dẫn khí không thấy bất thường",
    "pleura": "không thấy bất thường khoang màng phổi hai bên",
    "lymph_nodes": "không thấy hạch bất thường trung thất, rốn phổi và hố nách hai bên",
    "heart": "trong giới hạn bình thường",
    "great_vessels": "động mạch chủ và thân chung động mạch phổi không thấy giãn",
    "coronary": "không thấy vôi hóa động mạch vành",
    "esophagus": "không giãn",
    "bones": "trong giới hạn bình thường",
    "soft_tissue": "không thấy bất thường phần mềm",
    "breast": "không thấy khối bất thường",
    "neck_base": "tuyến giáp có kích thước bình thường",
    "adrenal": "không có khối bất thường",
    "devices": "không có",
    "conclusion_normal": (
        "Hiện không thấy khối - nốt bất thường hai phổi trên phim chụp CLVT phổi liều thấp"
    ),
    "conclusion_other": "không thấy bất thường có ý nghĩa ngoài phổi trên phim",
    # department normal template; printed after a measured diameter
    "aorta_reference": (
        "giãn động mạch chủ lên khi d ≥ 42 mm, phình động mạch chủ lên khi d ≥ 50 mm"
    ),
    "pulmonary_artery_reference": "giãn thân chung động mạch phổi khi d ≥ 31 mm",
    # a finding the form only names as "other" or "abnormal", and what the physician describes
    "other_finding": "bất thường khác",
    # findings of v2026 whose fields carry no phrase of their own in the pack
    "prior_category_0": "Lung-RADS lần chụp trước: 0",
    "chronic_nodular_disease": "nghĩ tới bệnh dạng nốt mạn tính",
    "pleural_contact": "tiếp xúc màng phổi tạng",
    "no_pleural_contact": "không tiếp xúc màng phổi tạng",
    "pleural_tenting": "co kéo màng phổi",
    "no_pleural_tenting": "không co kéo màng phổi",
    "pet_ct_negative": "PET/CT âm tính",
    "resolved": "không còn thấy trên phim này",
    # why an exam is category 0 (the other reasons are worded by the pack)
    "zero_comparison": "đang chờ phim chụp cũ để so sánh",
    # pack open question Q1: the form prints "phiên bản 2.0"; ACR v2022 is what the pack encodes
    "category_version": "dựa trên Lung-RADS phiên bản 2022",
}
DEFAULT_LABELS: dict[str, str] = {
    "comparison": "so sánh với phim trước",
    "lungs": "hai phổi và đường dẫn khí",
    "lungs_rest": "nhu mô phổi còn lại",
    "airway": "đường dẫn khí",
    "pleura": "màng phổi",
    "lymph_nodes": "hạch trung thất, rốn phổi",
    "heart": "tim và màng ngoài tim",
    "great_vessels": "động mạch chủ, động mạch phổi",
    "coronary": "vôi hóa động mạch vành",
    "esophagus": "thực quản",
    "bones": "xương",
    "soft_tissue": "phần mềm",
    "breast": "tuyến vú",
    "neck_base": "vùng nền cổ",
    "adrenal": "tuyến thượng thận",
    "devices": "thiết bị y khoa",
    "conclusion_normal": "kết luận bình thường",
    "conclusion_other": "bất thường khác",
    "recommendation": "khuyến nghị",
}
# The sentences for a normal finding, by phrase key, with their names: what a physician's template
# may reword. The wording of findings, reference values, categories and the version stay the pack's.
EDITABLE_PHRASES: dict[str, str] = {
    "comparison_none": DEFAULT_LABELS["comparison"],
    "lungs_normal": DEFAULT_LABELS["lungs"],
    **{key: label for key, label in DEFAULT_LABELS.items() if key in DEFAULT_PHRASES},
}

# Normal-type values print the template's default phrase, "other" values need the dictated
# description (`[mô tả?]` until it is given), a baseline nodule has no evolution phrase; every other
# value of a field read here needs a `report` phrase in the pack.
_NO_PHRASE_NEEDED = frozenset({"normal", "none", "absent", "other", "baseline", "yes"})
# Pack fields whose value phrases the renderer prints (``nodule.*`` is per nodule).
PHRASE_FIELDS = (
    "exam.follow_up_type",
    "nodule.attenuation",
    "nodule.lobe",
    "nodule.shape_2d",
    "nodule.shape_3d",
    "nodule.margin",
    "nodule.fat",
    "nodule.calcification",
    "nodule.calcification_pattern",
    "nodule.juxtapleural",
    "nodule.evolution",
    "nodule.suspicious_features",
    "lungs.fully_evaluable",
    "lungs.nodule_count",
    "lungs.other_findings",
    "airway.nodule",
    "cyst.type",
    "cyst.change",
    "pleura.findings",
    "lymph.mediastinal_hilar",
    "heart.status",
    "aorta.status",
    "coronary.calcification",
    "esophagus.status",
    "bones.status",
    "soft_tissue.status",
    "breast.status",
    "neck_base.status",
    "adrenal.status",
    "devices.status",
    "recommendation",
)
# Read the same way from a pack that has them (v2026).
OPTIONAL_PHRASE_FIELDS = ("lungs.consolidation", "cyst.component")
# A mass outside the lungs as the S line names it; the organ sentence only says "có khối".
_S_MASSES = {
    "breast.status": "khối tuyến vú",
    "adrenal.status": "khối tuyến thượng thận",
    "soft_tissue.status": "khối phần mềm",
    "pleura.findings": "khối màng phổi",
}
# Vessel diameters whose limits the pack gives (`measurements`).
VESSEL_FIELDS = ("aorta.ascending_diameter_mm", "pulmonary_artery.diameter_mm")
_NORMAL = frozenset({"normal", "none", "absent"})
# Never printed, and not named by the "not printed" reminder: kept with the case for screening
# eligibility and quality, or compared with the computed category (LUNGRADS_NODULE_MISMATCH).
NOT_IN_REPORT = frozenset(
    {
        "exam.clinical_diagnosis",  # the order's diagnosis is printed
        "exam.age_50_80",
        "exam.smoking_status",
        "exam.pack_years",
        "exam.years_since_quit",
        "exam.uspstf_eligible",
        "exam.image_quality",
        "exam.image_quality_pct",
        "nodule.measurement",
        "nodule.physician_category",
    }
)
# Values that say the same as saying nothing.
_NEUTRAL = frozenset({"baseline", "yes"})
# Field prefixes of the blocks a template may leave off: a value there turns the block on.
_BLOCK_FIELDS: dict[LungBlockType, tuple[str, ...]] = {
    LungBlockType.COMPARISON: (
        "exam.comparison",
        "exam.follow_up_type",
        "exam.prior_category_0",
    ),
    LungBlockType.LUNGS_AIRWAYS: ("lungs.", "nodules.", "airway.", "cyst."),
    LungBlockType.PLEURA: ("pleura.",),
    LungBlockType.LYMPH_NODES: ("lymph.",),
    LungBlockType.HEART: ("heart.",),
    LungBlockType.GREAT_VESSELS: ("aorta.", "pulmonary_artery."),
    LungBlockType.CORONARY: ("coronary.", "valve."),
    LungBlockType.ESOPHAGUS: ("esophagus.",),
    LungBlockType.BONES: ("bones.",),
    LungBlockType.SOFT_TISSUE: ("soft_tissue.",),
    LungBlockType.BREAST: ("breast.",),
    LungBlockType.NECK_BASE: ("neck_base.",),
    LungBlockType.ADRENAL: ("adrenal.",),
    LungBlockType.UPPER_ABDOMEN: ("upper_abdomen.",),
    LungBlockType.DEVICES: ("devices.",),
}
CATEGORY_CODES = ("0", "1", "2", "3", "4A", "4B", "4X")
# Organs printed as one sentence: status and description field of each block.
_ORGAN_BLOCKS: dict[LungBlockType, tuple[str, str]] = {
    LungBlockType.LYMPH_NODES: ("lymph.mediastinal_hilar", "lymph.description"),
    LungBlockType.HEART: ("heart.status", "heart.description"),
    LungBlockType.ESOPHAGUS: ("esophagus.status", "esophagus.description"),
    LungBlockType.BONES: ("bones.status", "bones.description"),
    LungBlockType.SOFT_TISSUE: ("soft_tissue.status", "soft_tissue.description"),
    LungBlockType.BREAST: ("breast.status", "breast.description"),
    LungBlockType.NECK_BASE: ("neck_base.status", "neck_base.description"),
    LungBlockType.ADRENAL: ("adrenal.status", "adrenal.description"),
    LungBlockType.DEVICES: ("devices.status", "devices.description"),
}


@dataclass(frozen=True)
class LungCategoryWording:
    """Conclusion and default management of one Lung-RADS category, from the pack."""

    conclusion: str
    management: str
    # category 1 also covers nodules with benign calcification or fat (ACR v2022)
    conclusion_with_nodules: str | None = None
    # management texts for a recommendation of the engine (its key), instead of `management`
    managements: Mapping[str, str] = field(default_factory=dict)


@dataclass(frozen=True)
class LungPackWording:
    """Report wording of the Lung-RADS pack: value phrases by field, category texts by code."""

    values: Mapping[str, Mapping[str, str]]
    categories: Mapping[str, LungCategoryWording]
    # vessel diameters by field: (smallest abnormal mm, its name), lowest first
    levels: Mapping[str, tuple[tuple[float, str], ...]] = field(default_factory=dict)

    def phrases(self, field_key: str) -> Mapping[str, str]:
        """Report phrase by value of a pack field; empty for a field the pack does not word."""
        return self.values.get(field_key, {})


def _vessel_levels(
    ontology: Mapping[str, object], problems: list[str]
) -> dict[str, tuple[tuple[float, str], ...]]:
    """The named limits of each vessel diameter (`measurements`), lowest first."""
    measurements = ontology.get("measurements")
    out: dict[str, tuple[tuple[float, str], ...]] = {}
    for path in VESSEL_FIELDS:
        entry = measurements.get(path) if isinstance(measurements, dict) else None
        levels = entry.get("levels") if isinstance(entry, dict) else None
        named = [
            (float(level["min"]), str(level["label"]))
            for level in (levels if isinstance(levels, list) else [])
            if isinstance(level, dict) and "min" in level and "label" in level
        ]
        if not named:
            problems.append(f"measurements {path}: no named levels")
        out[path] = tuple(sorted(named))
    return out


def wording_from_pack(ontology: Mapping[str, object]) -> LungPackWording:
    """Read the `report` phrases and category texts of a parsed pack ontology.

    Raises ``ValueError`` naming every phrase the renderer needs and the pack lacks, so a pack
    edit cannot silently drop a sentence from the report.
    """
    fields_raw = ontology.get("fields")
    fields_map = fields_raw if isinstance(fields_raw, dict) else {}
    values: dict[str, dict[str, str]] = {}
    problems: list[str] = []
    optional = [key for key in OPTIONAL_PHRASE_FIELDS if key in fields_map]
    for key in (*PHRASE_FIELDS, *optional):
        spec = fields_map.get(key)
        raw_values = spec.get("values") if isinstance(spec, dict) else None
        if not isinstance(raw_values, dict) or not raw_values:
            problems.append(f"{key}: no values")
            continue
        table: dict[str, str] = {}
        for name, entry in raw_values.items():
            phrase = entry.get("report") if isinstance(entry, dict) else None
            if isinstance(phrase, str) and phrase.strip():
                table[str(name)] = phrase.strip()
            elif name not in _NO_PHRASE_NEEDED:
                problems.append(f"{key}.{name}: no report phrase")
        values[key] = table
    assessment = ontology.get("assessment")
    cats_raw = assessment.get("categories") if isinstance(assessment, dict) else None
    categories: dict[str, LungCategoryWording] = {}
    for cat in cats_raw if isinstance(cats_raw, list) else []:
        if not isinstance(cat, dict):
            continue
        code = str(cat.get("code"))
        conclusion, management = cat.get("conclusion"), cat.get("management")
        if not isinstance(conclusion, str) or not isinstance(management, str):
            problems.append(f"category {code}: needs conclusion and management")
            continue
        extra, texts = cat.get("conclusion_with_nodules"), cat.get("managements")
        categories[code] = LungCategoryWording(
            conclusion=conclusion.strip(),
            management=management.strip().rstrip("."),
            conclusion_with_nodules=extra.strip() if isinstance(extra, str) else None,
            managements={
                str(k): str(v).strip().rstrip(".")
                for k, v in (texts if isinstance(texts, dict) else {}).items()
            },
        )
    problems += [f"category {c}: missing" for c in CATEGORY_CODES if c not in categories]
    levels = _vessel_levels(ontology, problems)
    if problems:
        raise ValueError("Lung-RADS pack lacks report wording: " + "; ".join(problems))
    return LungPackWording(values=values, categories=categories, levels=levels)


# Fleischner glossary: an opacity over 3 cm is a mass ("khối"), as sample 1 writes it.
MASS_MIN_MM = 30.0
# the department forms join conclusion parts with an en dash, U+2013
DASH = chr(0x2013)

_STATUS_MAP = {
    FieldStatus.CONFIRMED: SpanStatus.CONFIRMED,
    FieldStatus.SUGGESTED: SpanStatus.SUGGESTED,
    FieldStatus.MISSING: SpanStatus.MISSING,
    FieldStatus.UNKNOWN: SpanStatus.MISSING,
}


@dataclass(frozen=True)
class LungRadsSuggestion:
    """What the Lung-RADS engine suggests for the exam; the physician's choice wins."""

    category: str | None = None
    s_modifier: bool = False
    # findings that may need the S modifier (field paths): printed as a suggestion
    s_reasons: tuple[str, ...] = ()
    recommendation: str | None = None  # key, for the management text of the printed category


@dataclass(frozen=True)
class LungReportContext:
    """Everything the lung renderer needs; all derived, nothing stored."""

    template: LungReportTemplate
    order: Order
    fields: Mapping[str, FieldState]
    nodule_ids: Sequence[int]
    wording: LungPackWording
    suggestion: LungRadsSuggestion | None = None
    # mean diameters the category was computed with (v2026 reads whole millimetres)
    means: Mapping[int, float] = field(default_factory=dict)
    section_edits: Mapping[str, str] = field(default_factory=dict)
    section_formats: Mapping[str, Sequence[FormattedLine]] = field(default_factory=dict)
    confirmed_defaults: Collection[str] = ()


def mean_diameter_mm(long_axis: float, short_axis: float) -> float:
    """ACR note 4: mean of long and short axis, rounded half up to one decimal."""
    mean = (Decimal(str(long_axis)) + Decimal(str(short_axis))) / 2
    return float(mean.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def dims_list(value: FieldValue) -> list[float]:
    """Dimensions present in a dims value, in order.

    The pack's sizes are "trục dài x trục ngắn" (``long_mm``, ``short_mm``, as the field
    registry and the engine store them); the three TI-RADS axes are read too.
    """
    if not isinstance(value, dict):
        return []
    keys = ("long_mm", "short_mm", "length_mm", "width_mm", "ap_mm")
    return [float(v) for k in keys if (v := value.get(k)) is not None]


def document_text(doc: ReportDocument) -> str:
    """Plain text of a report body, as printed (used by tests and reviewers)."""
    out: list[str] = []
    for section in doc.sections:
        out.append(f"{section.title}:")
        out.extend("  " * line.indent + line.text for line in section.lines)
    return "\n".join(out) + "\n"


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _number(value: FieldValue) -> float | None:
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    return float(value)


class _Builder:
    def __init__(self, ctx: LungReportContext) -> None:
        self.ctx = ctx
        self.defaults_in_use: list[str] = []
        self.phrases = {**DEFAULT_PHRASES, **ctx.template.phrases}
        self.wording = ctx.wording
        # fields said by a sentence that carries no span of theirs (see ``unprinted``)
        self.covered: set[str] = set()

    def pack(self, field_key: str) -> Mapping[str, str]:
        """Report phrases of a pack field, by value."""
        return self.wording.phrases(field_key)

    # -- spans -----------------------------------------------------------------
    def state(self, path: str) -> FieldState | None:
        return self.ctx.fields.get(path)

    def value(self, path: str) -> FieldValue:
        st = self.state(path)
        return st.value if st else None

    def text_value(self, path: str) -> str | None:
        v = self.value(path)
        return v.strip() if isinstance(v, str) and v.strip() else None

    def span(self, path: str, text: str) -> ReportSpan:
        st = self.state(path)
        status = _STATUS_MAP[st.status] if st else SpanStatus.MISSING
        return ReportSpan(text=text, status=status, field=path)

    @staticmethod
    def missing(path: str, label: str) -> ReportSpan:
        return ReportSpan(text=f"[{label}?]", status=SpanStatus.MISSING, field=path)

    @staticmethod
    def text(text: str) -> ReportSpan:
        return ReportSpan(text=text)

    def default(self, key: str, phrase_key: str | None = None, capital: bool = False) -> ReportSpan:
        confirmed = key in self.ctx.confirmed_defaults
        if not confirmed and key not in self.defaults_in_use:
            self.defaults_in_use.append(key)
        status = SpanStatus.DEFAULT_CONFIRMED if confirmed else SpanStatus.DEFAULT
        phrase = self.phrases[phrase_key or key]
        return ReportSpan(
            text=_capital(phrase) if capital else phrase, status=status, default_key=key
        )

    def choice(self, path: str, table: Mapping[str, str]) -> str | None:
        v = self.value(path)
        return table.get(v) if isinstance(v, str) else None

    def multi(self, path: str, table: Mapping[str, str]) -> list[str]:
        v = self.value(path)
        items = v if isinstance(v, list) else []
        return [table[i] for i in items if i in table]

    def line(self, block: LungTemplateBlock, body: list[ReportSpan]) -> ReportLine:
        """``Label: body.`` or ``Body.``; the first span is capitalised when there is no label."""
        if block.label:
            spans = [self.text(f"{block.label}: "), *body]
        else:
            first = body[0]
            spans = [first.model_copy(update={"text": _capital(first.text)}), *body[1:]]
        return ReportLine(spans=[*spans, self.text(".")])

    def unnamed(self, path: str) -> list[ReportSpan]:
        """A finding given only as "other": `[mô tả?]` until the physician describes it."""
        named = self.span(path, self.phrases["other_finding"])
        return [named, self.text(" "), self.missing(path, "mô tả")]

    def listed(
        self, path: str, table: Mapping[str, str], description: str | None = None
    ) -> list[ReportSpan]:
        """The items of a multi field as one phrase; "other" asks for its description.

        Items the description already names are left to it.
        """
        value = self.value(path)
        items = value if isinstance(value, list) else []
        said = (description or "").casefold()
        found = [table[i] for i in items if i in table and table[i].casefold() not in said]
        spans = [self.span(path, ", ".join(found))] if found else []
        if "other" in items and "other" not in table and description is None:
            spans += [*([self.text(", ")] if spans else []), *self.unnamed(path)]
        if items and description is not None:
            self.covered.add(path)
        return spans

    def organ_spans(
        self, status_path: str, description_path: str | None, table: Mapping[str, str]
    ) -> list[ReportSpan]:
        """What was found in an organ: its status and description; empty when nothing abnormal.

        The description speaks for the status, unless the status names a finding the description
        does not repeat ("biến đổi thoái hóa", "có khối"): then both are printed.
        """
        status = self.value(status_path)
        abnormal = isinstance(status, str) and status not in _NORMAL
        phrase = table.get(status) if isinstance(status, str) and abnormal else None
        unnamed = status in ("abnormal", "other")
        if description_path and (desc := self.text_value(description_path)):
            desc = desc.rstrip(".")
            self.covered.add(status_path)
            if phrase and not unnamed and phrase.casefold() not in desc.casefold():
                named = self.span(status_path, phrase)
                return [named, self.text(". "), self.span(description_path, _capital(desc))]
            return [self.span(description_path, desc)]
        if not abnormal:
            return []
        if phrase and not (unnamed and description_path):
            return [self.span(status_path, phrase)]
        named = self.span(status_path, phrase or self.phrases["other_finding"])
        return [named, self.text(" "), self.missing(description_path or status_path, "mô tả")]

    def organ(
        self,
        block: LungTemplateBlock,
        key: str,
        status_path: str,
        description_path: str,
    ) -> list[ReportLine]:
        """A one-sentence organ block: what was found, else the normal sentence or its default."""
        spans = self.organ_spans(status_path, description_path, self.pack(status_path))
        if spans:
            return [self.line(block, spans)]
        if self.value(status_path) in _NORMAL:
            return [self.line(block, [self.span(status_path, self.phrases[key])])]
        return [self.line(block, [self.default(key)])]

    # -- description -----------------------------------------------------------
    def description(self) -> list[ReportLine]:
        lines: list[ReportLine] = []
        for block in self.ctx.template.blocks:
            if block.enabled or self.dictated(block.type):
                lines.extend(
                    mark_heading(self.block(block), f"{block.label}:", block.heading_marks)
                )
        return lines

    def dictated(self, block: LungBlockType) -> bool:
        """Something was said of the block's organ: it is printed even when the template is off."""
        prefixes = _BLOCK_FIELDS.get(block, ())
        return any(
            path.startswith(prefixes) and st.value not in (None, "", False) and st.value != []
            for path, st in self.ctx.fields.items()
        )

    def block(self, block: LungTemplateBlock) -> list[ReportLine]:
        t = block.type
        if t is LungBlockType.COMPARISON:
            return [ReportLine(spans=self.comparison_spans()), *self.follow_up_line()]
        if t is LungBlockType.LUNGS_AIRWAYS:
            return self.lungs(block)
        if t is LungBlockType.PLEURA:
            return self.pleura(block)
        if t in _ORGAN_BLOCKS:
            return self.organ(block, t.value, *_ORGAN_BLOCKS[t])
        if t is LungBlockType.GREAT_VESSELS:
            return self.great_vessels(block)
        if t is LungBlockType.CORONARY:
            return self.coronary(block)
        if t is LungBlockType.UPPER_ABDOMEN:
            desc = self.text_value("upper_abdomen.description")
            if not desc:
                return []
            return [self.line(block, [self.span("upper_abdomen.description", desc.rstrip("."))])]
        if t is LungBlockType.CUSTOM and block.text:
            lines = template_lines(block.text, block.text_format)
            return [line for line in lines if line.text.strip()]
        return []

    def follow_up_line(self) -> list[ReportLine]:
        """Which follow-up this exam is, when the physician said it."""
        path = "exam.follow_up_type"
        phrase = self.choice(path, self.pack(path))
        lines = [self.sentence([self.span(path, phrase)])] if phrase else []
        path = "exam.prior_category_0"
        if self.value(path) is True:
            lines.append(self.sentence([self.span(path, self.phrases["prior_category_0"])]))
        return lines

    def comparison_spans(self) -> list[ReportSpan]:
        path = "exam.comparison"
        v = self.value(path)
        if v == "available":
            date_path = "exam.comparison_date"
            date = self.text_value(date_path)
            when = (
                self.span(date_path, printed_date(date))
                if date
                else self.missing(date_path, "ngày phim")
            )
            return [
                self.span(path, "Đối chiếu với phim chụp CLVT phổi liều thấp ngày "),
                when,
                self.text(":"),
            ]
        if v == "pending":
            return [self.span(path, "Đang chờ phim chụp cũ để đối chiếu.")]
        if v == "none":
            return [self.span(path, self.phrases["comparison_none"] + ".")]
        return [self.missing(path, "so sánh với phim trước")]

    def lungs(self, block: LungTemplateBlock) -> list[ReportLine]:
        """Nodules, cysts, other lung findings and the airway; one normal sentence if none."""
        findings = [ReportLine(spans=s) for s in (self.not_evaluable(), self.nodule_count()) if s]
        findings += [ReportLine(spans=self.nodule_sentence(nid)) for nid in self.ctx.nodule_ids]
        cyst, airway = self.cyst_spans(), self.airway_spans()
        if cyst:
            findings.append(self.sentence([*cyst, *self.extra("cyst.description")]))
        findings += self.other_lung_lines()
        dense = "lungs.consolidation"
        if self.value(dense) == "none":
            self.covered.add(dense)  # the normal sentences say it
        if airway:
            findings.append(self.sentence([*airway, *self.extra("airway.description")]))
        body: list[ReportLine]
        if not findings:
            # the normal sentence already says the airways are normal
            body = [ReportLine(spans=[self.default("lungs_normal"), self.text(".")])]
            if self.value("airway.nodule") == "none":
                self.covered.add("airway.nodule")
        else:
            body = [*findings, ReportLine(spans=[self.default("lungs_rest"), self.text(".")])]
            if not airway:
                body.append(ReportLine(spans=[*self.normal_airway(), self.text(".")]))
        if not block.label:
            return body
        heading = self.text(f"{block.label}:")
        if len(body) == 1:
            return [ReportLine(spans=[heading, self.text(" "), *body[0].spans])]
        return [ReportLine(spans=[heading]), *body]

    def sentence(self, spans: list[ReportSpan]) -> ReportLine:
        """The spans as one sentence, its first letter capitalised."""
        first = spans[0].model_copy(update={"text": _capital(spans[0].text)})
        return ReportLine(spans=[first, *spans[1:], self.text(".")])

    def extra(self, path: str) -> list[ReportSpan]:
        """A free description added to a finding."""
        desc = self.text_value(path)
        return [self.text(", "), self.span(path, desc.rstrip("."))] if desc else []

    def not_evaluable(self) -> list[ReportSpan]:
        """That part of the lungs could not be evaluated (category 0), or nothing."""
        path = "lungs.fully_evaluable"
        phrase = self.choice(path, self.pack(path))
        if self.value(path) != "no" or not phrase:
            return []
        return [self.span(path, _capital(phrase)), self.text(".")]

    def undescribed_nodules(self) -> list[ReportSpan]:
        """The number of nodules that was said while none is described: asks for them."""
        path = "lungs.nodule_count"
        count = self.value(path)
        phrase = self.choice(path, self.pack(path))
        if self.ctx.nodule_ids or count == "none" or not phrase:
            return []
        asked = self.missing(path, "mô tả nốt")
        return [self.span(path, _capital(phrase)), self.text(" "), asked, self.text(".")]

    def nodule_count(self) -> list[ReportSpan]:
        """The dictated number of nodules, where the described nodules do not already say it."""
        path = "lungs.nodule_count"
        if not self.ctx.nodule_ids:
            if self.value(path) == "none":
                self.covered.add(path)  # the normal sentences say it
            return self.undescribed_nodules()
        described = len(self.ctx.nodule_ids)
        enough = {"single": 1, "multiple_lt10": 2, "multiple_gt10": 11}.get(str(self.value(path)))
        phrase = self.choice(path, self.pack(path))
        if enough is None or phrase is None or described >= enough:
            if enough is not None:
                self.covered.add(path)
            return []
        return [self.text("Ghi nhận "), self.span(path, phrase), self.text(".")]

    def other_lung_lines(self) -> list[ReportLine]:
        desc = self.text_value("lungs.other_description")
        found = self.listed("lungs.other_findings", self.pack("lungs.other_findings"), desc)
        lines = (
            [ReportLine(spans=[self.text("Ghi nhận "), *found, self.text(".")])] if found else []
        )
        dense = self.consolidation()
        if dense:
            lines.append(ReportLine(spans=[self.text("Ghi nhận "), dense, self.text(".")]))
        path = "lungs.chronic_nodular_disease"
        if self.value(path) is True:
            span = self.span(path, self.phrases["chronic_nodular_disease"])
            lines.append(self.sentence([span]))
        if desc:
            span = self.span("lungs.other_description", _capital(desc.rstrip(".")))
            lines.append(ReportLine(spans=[span, self.text(".")]))
        return lines

    def consolidation(self) -> ReportSpan | None:
        """A segmental or lobar consolidation (v2026)."""
        path = "lungs.consolidation"
        phrase = self.choice(path, self.pack(path))
        return self.span(path, phrase) if phrase else None

    def normal_airway(self) -> list[ReportSpan]:
        """The normal airway sentence: dictated, or the default to confirm."""
        path = "airway.nodule"
        if self.value(path) == "none":
            return [self.span(path, self.phrases["airway"])]
        return [self.default("airway")]

    def change(self, path: str, table: Mapping[str, str]) -> list[ReportSpan]:
        """How a finding changed since the prior exam; a first reading has no phrase."""
        phrase = self.choice(path, table)
        return [self.text(f" {DASH} "), self.span(path, phrase)] if phrase else []

    def airway_spans(self) -> list[ReportSpan]:
        """The airway nodule, or nothing when none was found."""
        path = "airway.nodule"
        value = self.value(path)
        evolution = self.value("airway.evolution")
        details = self.value("airway.contains_air") is True or evolution not in (None, "baseline")
        described = value != "none" and self.text_value("airway.description") is not None
        phrase = self.choice(path, self.pack(path)) if value != "none" else None
        if phrase is None and not (value is None and details) and not described:
            return []
        out = [self.span(path, phrase) if phrase else self.missing(path, "nốt đường thở")]
        if self.value("airway.contains_air") is True:
            out += [self.text(", "), self.span("airway.contains_air", "có khí bên trong")]
        return [*out, *self.change("airway.evolution", self.pack("nodule.evolution"))]

    def cyst_spans(self) -> list[ReportSpan]:
        """The atypical cyst, or nothing when none was found."""
        details = any(
            self.value(p) not in (None, "", "baseline")
            for p in (
                "cyst.lobe",
                "cyst.change",
                "cyst.description",
                "cyst.component",
                "cyst.component_change",
            )
            if (p, self.value(p)) != ("cyst.component", "none")
        )
        phrase = self.choice("cyst.type", self.pack("cyst.type"))
        if phrase is None and not details:
            return []
        out = [
            self.span("cyst.type", phrase)
            if phrase
            else self.missing("cyst.type", "loại nang phổi")
        ]
        lobe = self.choice("cyst.lobe", self.pack("nodule.lobe"))
        if lobe:
            out += [self.text(" "), self.span("cyst.lobe", lobe)]
        return [*out, *self.cyst_component(), *self.change("cyst.change", self.pack("cyst.change"))]

    def cyst_component(self) -> list[ReportSpan]:
        """The solid or ground-glass part of a cyst, and how it changed (v2026)."""
        path, changed = "cyst.component", "cyst.component_change"
        phrase = self.choice(path, self.pack(path))
        change = self.choice(changed, self.pack("nodule.evolution"))
        if phrase is None and change is None:
            return []
        part = self.span(path, phrase) if phrase else self.missing(path, "thành phần kèm theo nang")
        out = [self.text(", "), part]
        if change:
            out += [self.text(" ("), self.span(changed, change), self.text(")")]
        return out

    # -- nodules ---------------------------------------------------------------
    def nodule_mean(self, nid: int) -> tuple[float | None, str]:
        """Mean diameter and the path it comes from (dictated, else from the two axes)."""
        p = f"nodules.{nid}"
        dictated = _number(self.value(f"{p}.mean_diameter_mm"))
        if dictated is not None:
            return dictated, f"{p}.mean_diameter_mm"
        dims = dims_list(self.value(f"{p}.size"))
        if len(dims) >= 2 and nid in self.ctx.means:
            return self.ctx.means[nid], f"{p}.size"
        if len(dims) >= 2:
            return mean_diameter_mm(max(dims[:2]), min(dims[:2])), f"{p}.size"
        if len(dims) == 1:
            return dims[0], f"{p}.size"
        return None, f"{p}.size"

    def nodule_noun(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        mean, _ = self.nodule_mean(nid)
        noun = "Khối" if mean is not None and mean >= MASS_MIN_MM else "Nốt"
        att = self.choice(f"{p}.attenuation", self.pack("nodule.attenuation"))
        att_span = (
            self.span(f"{p}.attenuation", att)
            if att
            else self.missing(f"{p}.attenuation", "tỷ trọng")
        )
        if self.resolved(nid) and not att:
            att_span = self.text("phổi")
        lobe = self.choice(f"{p}.lobe", self.pack("nodule.lobe"))
        lobe_span = self.span(f"{p}.lobe", lobe) if lobe else self.missing(f"{p}.lobe", "vị trí")
        return [self.text(f"{noun} "), att_span, self.text(" "), lobe_span]

    def resolved(self, nid: int) -> bool:
        """The nodule of the prior exam is gone (v2026): nothing more is asked of it."""
        return self.value(f"nodules.{nid}.resolved") is True

    def size_spans(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        dims = dims_list(self.value(f"{p}.size"))
        mean, mean_path = self.nodule_mean(nid)
        out: list[ReportSpan] = []
        if len(dims) >= 2:
            axes = " x ".join(format_number(d) for d in dims)
            out = [self.text(", kích thước ~ "), self.span(f"{p}.size", f"{axes} mm")]
            if mean is not None:
                text = f"đường kính trung bình ~ {format_number(mean)} mm"
                out += [self.text(" ("), self.span(mean_path, text), self.text(")")]
        elif mean is not None:
            out = [self.text(", đường kính ~ "), self.span(mean_path, f"{format_number(mean)} mm")]
        elif not self.resolved(nid):
            out = [self.text(", kích thước "), self.missing(f"{p}.size", "kích thước")]
        out += self.solid_component(nid)
        volume = _number(self.value(f"{p}.volume_mm3"))
        if volume is not None:
            out += [
                self.text(", thể tích ~ "),
                self.span(f"{p}.volume_mm3", f"{volume:.0f} mm³"),
            ]
        if prior := self.prior_number(f"{p}.prior_volume_mm3", "mm³"):
            if volume is None:
                out += [self.text(", thể tích trên phim trước ~ "), prior]
            else:
                out += [self.text(" (trước ~ "), prior, self.text(")")]
        return out

    def prior_number(self, path: str, unit: str) -> ReportSpan | None:
        """A measurement of the prior exam."""
        value = _number(self.value(path))
        return self.span(path, f"{format_number(value)} {unit}") if value is not None else None

    def solid_component(self, nid: int) -> list[ReportSpan]:
        """Size, volume and change of the solid component; asked for in a part-solid nodule."""
        p = f"nodules.{nid}.solid_component"
        size, volume = _number(self.value(f"{p}_mm")), _number(self.value(f"{p}_volume_mm3"))
        change = self.choice(f"{p}_evolution", self.pack("nodule.evolution"))
        part_solid = self.value(f"nodules.{nid}.attenuation") == "part_solid"
        before = [
            prior
            for name, unit in (("_mm", "mm"), ("_volume_mm3", "mm³"))
            if (prior := self.prior_number(f"nodules.{nid}.prior_solid_component{name}", unit))
        ]
        if size is None and volume is None and change is None and not part_solid and not before:
            return []
        measured = []
        if size is not None:
            measured.append(self.span(f"{p}_mm", f"{format_number(size)} mm"))
        if volume is not None:
            measured.append(self.span(f"{p}_volume_mm3", f"{volume:.0f} mm³"))
        if not measured:
            measured.append(self.missing(f"{p}_mm", "phần đặc"))
        out = [self.text(", phần đặc ~ "), measured[0]]
        for span in measured[1:]:
            out += [self.text(", thể tích phần đặc ~ "), span]
        notes = [[self.span(f"{p}_evolution", change)]] if change else []
        if before:
            joined = [before[0], *(s for b in before[1:] for s in (self.text(" / "), b))]
            notes.append([self.text("trước ~ "), *joined])
        if notes:
            joined = [*notes[0], *(s for n in notes[1:] for s in (self.text(", "), *n))]
            out += [self.text(" ("), *joined, self.text(")")]
        return out

    def feature_spans(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        out: list[ReportSpan] = []
        for name in ("juxtapleural", "shape_2d", "shape_3d", "margin"):
            phrase = self.choice(f"{p}.{name}", self.pack(f"nodule.{name}"))
            if phrase:
                out += [self.text(", "), self.span(f"{p}.{name}", phrase)]
            if name == "juxtapleural":
                out += self.said_flags(nid, "pleural_contact", "pleural_tenting")
        calc = self.choice(f"{p}.calcification", self.pack("nodule.calcification"))
        patterns = self.multi(
            f"{p}.calcification_pattern", self.pack("nodule.calcification_pattern")
        )
        if calc:
            out += [self.text(", "), self.span(f"{p}.calcification", calc)]
        if patterns:
            kinds = ", ".join(patterns)
            prefix = " (" if calc else ", vôi hóa "
            out += [self.text(prefix), self.span(f"{p}.calcification_pattern", kinds)]
            if calc:
                out.append(self.text(")"))
        fat = self.choice(f"{p}.fat", self.pack("nodule.fat"))
        if fat:
            out += [self.text(", "), self.span(f"{p}.fat", fat)]
        if self.value(f"{p}.cavitary") is True:
            out += [self.text(", "), self.span(f"{p}.cavitary", "có hang")]
        desc = self.text_value(f"{p}.other_description")
        suspicious = self.listed(
            f"{p}.suspicious_features", self.pack("nodule.suspicious_features"), desc
        )
        if suspicious:
            out += [self.text(", "), *suspicious]
        if desc:
            out += [self.text(", "), self.span(f"{p}.other_description", desc.rstrip("."))]
        if self.value(f"{p}.proven_benign") is True:
            out += [self.text(", "), self.span(f"{p}.proven_benign", "đã chứng minh lành tính")]
        if self.value(f"{p}.pet_ct_negative") is True:
            out += self.said_flags(nid, "pet_ct_negative")
        return out

    def said_flags(self, nid: int, *names: str) -> list[ReportSpan]:
        """Flags whose "no" matters as much as their "yes"."""
        out: list[ReportSpan] = []
        for name in names:
            path = f"nodules.{nid}.{name}"
            value = self.value(path)
            if isinstance(value, bool):
                key = name if value else f"no_{name}"
                out += [self.text(", "), self.span(path, self.phrases[key])]
        return out

    def evolution_spans(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        evo = self.value(f"{p}.evolution")
        dims = " x ".join(format_number(d) for d in dims_list(self.value(f"{p}.prior_size")))
        prior = self.span(f"{p}.prior_size", f"{dims} mm") if dims else None
        phrase = self.choice(f"{p}.evolution", self.pack("nodule.evolution"))
        if self.resolved(nid):
            out = [self.text(", "), self.span(f"{p}.resolved", self.phrases["resolved"])]
            if prior:
                out += [self.text(" (trước ~ "), prior, self.text(")")]
            return out
        if phrase:
            out = [self.text(f" {DASH} "), self.span(f"{p}.evolution", phrase)]
            if prior:
                out += [self.text(" (trước ~ "), prior, self.text(")")]
            return out
        if prior:
            return [self.text(f" {DASH} kích thước trên phim trước ~ "), prior]
        if evo is None and self.value("exam.comparison") == "available":
            return [self.text(f" {DASH} "), self.missing(f"{p}.evolution", "diễn biến")]
        return []

    def prior_category(self, nid: int) -> list[ReportSpan]:
        path = f"nodules.{nid}.prior_category"
        code = self.text_value(path)
        if code is None:
            return []
        return [self.text(f" {DASH} Lung-RADS lần trước: "), self.span(path, code)]

    def location_ref(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        se, im = _number(self.value(f"{p}.series")), _number(self.value(f"{p}.image"))
        if se is None and im is None:
            return []
        parts: list[ReportSpan] = [self.text(" (")]
        if se is not None:
            parts.append(self.span(f"{p}.series", f"Se {format_number(se)}"))
        if im is not None:
            if se is not None:
                parts.append(self.text(", "))
            parts.append(self.span(f"{p}.image", f"Im {format_number(im)}"))
        return [*parts, self.text(")")]

    def nodule_sentence(self, nid: int) -> list[ReportSpan]:
        return [
            *self.nodule_noun(nid),
            *self.location_ref(nid),
            *self.size_spans(nid),
            *self.feature_spans(nid),
            *self.evolution_spans(nid),
            *self.prior_category(nid),
            self.text("."),
        ]

    # -- other organs ----------------------------------------------------------
    def pleura(self, block: LungTemplateBlock) -> list[ReportLine]:
        status = self.value("pleura.status")
        desc = self.text_value("pleura.description")
        spans = self.listed("pleura.findings", self.pack("pleura.findings"), desc)
        if desc:
            desc = desc.rstrip(".")
            named = [*spans, self.text(". ")] if spans else []
            spans = [*named, self.span("pleura.description", _capital(desc) if spans else desc)]
        if spans:
            if desc or status == "abnormal":
                self.covered.add("pleura.status")
            return [self.line(block, spans)]
        if status == "normal":
            return [self.line(block, [self.span("pleura.status", self.phrases["pleura"])])]
        if status == "abnormal":
            self.covered.add("pleura.status")
            return [self.line(block, [self.missing("pleura.findings", "bất thường màng phổi")])]
        return [self.line(block, [self.default("pleura")])]

    def dilated(self, path: str) -> ReportSpan | None:
        """What a vessel's measured diameter is called above the department's limits."""
        d = _number(self.value(path))
        levels = self.wording.levels.get(path, ())
        names = [name for limit, name in levels if d is not None and d >= limit]
        return self.span(path, names[-1][:1].lower() + names[-1][1:]) if names else None

    def great_vessels(self, block: LungTemplateBlock) -> list[ReportLine]:
        """The sentence follows the measured diameters, then one line per diameter."""
        wide = [span for path in VESSEL_FIELDS if (span := self.dilated(path))]
        if wide:
            if self.value("aorta.status") == "enlarged":
                self.covered.add("aorta.status")
            body = wide[:1]
            for span in wide[1:]:
                body += [self.text(", "), span]
        elif spans := self.organ_spans("aorta.status", None, self.pack("aorta.status")):
            body = spans
        elif self.value("aorta.status") in _NORMAL:
            body = [self.span("aorta.status", self.phrases["great_vessels"])]
        else:
            body = [self.default("great_vessels")]
        lines = [self.line(block, body)]
        for path, label, ref in (
            (
                "aorta.ascending_diameter_mm",
                "Đường kính ngang động mạch chủ lên",
                "aorta_reference",
            ),
            (
                "pulmonary_artery.diameter_mm",
                "Đường kính ngang thân chung động mạch phổi",
                "pulmonary_artery_reference",
            ),
        ):
            d = _number(self.value(path))
            if d is None:
                continue
            lines.append(
                ReportLine(
                    spans=[
                        self.text(f"{label} ~ "),
                        self.span(path, f"{format_number(d)} mm"),
                        self.text(f" ({self.phrases[ref]})."),
                    ]
                )
            )
        if self.value("aorta.wall_calcification") is True:
            span = self.span("aorta.wall_calcification", "Vôi hóa thành quai động mạch chủ")
            lines.append(ReportLine(spans=[span, self.text(".")]))
        return lines

    def coronary(self, block: LungTemplateBlock) -> list[ReportLine]:
        path = "coronary.calcification"
        grade = self.value(path)
        phrase = self.choice(path, self.pack(path)) if grade != "none" else None
        desc = self.text_value("coronary.description")
        if phrase:
            spans = [self.span(path, phrase)]
            if desc:
                spans += [self.text(" ("), self.span("coronary.description", desc), self.text(")")]
        elif desc:
            self.covered.add(path)
            spans = [self.span("coronary.description", desc.rstrip("."))]
        elif grade == "none":
            spans = [self.span(path, self.phrases["coronary"])]
        else:
            spans = [self.default("coronary")]
        lines = [self.line(block, spans)]
        if valve := self.text_value("valve.description"):
            span = self.span("valve.description", _capital(valve.rstrip(".")))
            lines.append(ReportLine(spans=[span, self.text(".")]))
        return lines

    # -- conclusion ------------------------------------------------------------
    def conclusion(self) -> list[ReportLine]:
        lines: list[ReportLine] = []
        if self.value("exam.comparison") == "available":
            lines.append(ReportLine(spans=self.comparison_spans()))
        known_cancer = self.value("exam.known_lung_cancer") is True
        free = self.text_value("impression.other")
        if known_cancer:
            # ACR note 16: no longer screening, so no Lung-RADS category; the physician writes it
            if free:
                lines.extend(self.free_lines("impression.other", free))
            else:
                lines.append(ReportLine(spans=[self.missing("impression.other", "kết luận")]))
            if self.value("incidental.significant") is True or self.value("incidental.description"):
                lines.append(ReportLine(spans=self.other_significant()))
            lines.extend(self.recommendation_lines(None))
            return lines
        category = self.category()
        # a category 0 gives its reason in the category line
        not_evaluable = [] if category[0] == "0" else self.not_evaluable()
        lesions = [ReportLine(spans=s) for s in (not_evaluable, self.undescribed_nodules()) if s]
        lesions += [ReportLine(spans=self.nodule_conclusion(nid)) for nid in self.ctx.nodule_ids]
        lesions += [self.sentence(s) for s in (self.cyst_spans(), self.airway_spans()) if s]
        if not lesions and self.value("lungs.fully_evaluable") != "no":
            lesions = [ReportLine(spans=[self.default("conclusion_normal"), self.text(".")])]
        lines.extend(lesions)
        if free:
            lines.extend(self.free_lines("impression.other", free))
        lines.append(ReportLine(spans=self.category_spans(category)))
        lines.append(ReportLine(spans=self.other_significant()))
        lines.extend(self.recommendation_lines(category))
        return lines

    def free_lines(self, path: str, text: str) -> list[ReportLine]:
        return [
            ReportLine(spans=[self.span(path, t.strip())]) for t in text.splitlines() if t.strip()
        ]

    def nodule_conclusion(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        mean, mean_path = self.nodule_mean(nid)
        spans = self.nodule_noun(nid)
        if mean is not None:
            spans += [
                self.text(", đường kính trung bình ~ "),
                self.span(mean_path, f"{format_number(mean)} mm"),
            ]
        calc = self.value(f"{p}.calcification")
        if calc == "benign":
            spans += [
                self.text(", "),
                self.span(f"{p}.calcification", self.pack("nodule.calcification")["benign"]),
            ]
        return [*spans, *self.evolution_spans(nid), self.text(".")]

    def category(self) -> tuple[str | None, ReportSpan | None]:
        """Printed category: the physician's, else the engine's suggestion (marked suggested)."""
        path = "impression.category"
        v = self.value(path)
        categories = self.wording.categories
        if isinstance(v, str) and v in categories:
            return v, None
        suggestion = self.ctx.suggestion
        if suggestion and suggestion.category in categories:
            return suggestion.category, ReportSpan(text="", status=SpanStatus.SUGGESTED, field=path)
        return None, None

    def s_modifier(self) -> bool:
        stated = self.value("incidental.significant")
        if isinstance(stated, bool):
            return stated
        return bool(self.ctx.suggestion and self.ctx.suggestion.s_modifier)

    def category_spans(self, category: tuple[str | None, ReportSpan | None]) -> list[ReportSpan]:
        path = "impression.category"
        code, suggested = category
        if code is None:
            return [
                self.text("Phân loại Lung-RADS: "),
                self.missing(path, "phân loại Lung-RADS"),
                self.text("."),
            ]
        wording = self.wording.categories[code]
        lead = wording.conclusion
        if self.ctx.nodule_ids and wording.conclusion_with_nodules:
            lead = wording.conclusion_with_nodules
        reason = self.zero_reason() if code == "0" else []
        label = f"{code}S" if self.s_modifier() else code
        level = (
            suggested.model_copy(update={"text": label}) if suggested else self.span(path, label)
        )
        return [
            *([self.text(f"{lead} ("), *reason, self.text(")")] if reason else []),
            self.text(f"{'' if reason else lead} {DASH} phân loại Lung-RADS "),
            level,
            self.text(f" {DASH} {self.phrases['category_version']}."),
        ]

    def zero_reason(self) -> list[ReportSpan]:
        """Why the exam is category 0; what only suggests it, when nothing else sets it."""
        reasons: list[ReportSpan] = []
        if self.value("exam.comparison") == "pending":
            reasons.append(self.span("exam.comparison", self.phrases["zero_comparison"]))
        path = "lungs.fully_evaluable"
        if self.value(path) == "no":
            reasons.append(self.span(path, self.pack(path)["no"]))
        if not reasons and (dense := self.consolidation()):
            reasons.append(dense)
        found = self.value("lungs.other_findings")
        if not reasons and isinstance(found, list) and "infection" in found:
            path = "lungs.other_findings"
            reasons.append(self.span(path, self.pack(path)["infection"]))
        if not reasons:
            return [self.missing("impression.category", "lý do")]
        out = reasons[:1]
        for span in reasons[1:]:
            out += [self.text("; "), span]
        return out

    def s_reason(self, path: str) -> ReportSpan | None:
        """A finding that may need S, in the words of the description; marked as a suggestion."""
        if path in VESSEL_FIELDS:
            wide, d = self.dilated(path), _number(self.value(path))
            text = f"{wide.text} ~ {format_number(d)} mm" if wide and d is not None else None
        elif path in _S_MASSES:
            desc = self.text_value(f"{path.split('.')[0]}.description")
            text = f"{_S_MASSES[path]} ({desc.rstrip('.')})" if desc else _S_MASSES[path]
        else:
            described = f"{path.split('.')[0]}.description"
            text = self.choice(path, self.pack(path))
            if path != "coronary.calcification":  # its description only lists the arteries
                text = self.text_value(described) or text
        if not text:
            return None
        return ReportSpan(text=text.rstrip("."), status=SpanStatus.SUGGESTED, field=path)

    def other_significant(self) -> list[ReportSpan]:
        """Findings outside the lungs that matter: described, else what suggests S, else none."""
        lead = self.text("Các bất thường có ý nghĩa khác: ")
        if self.value("incidental.significant") is True:
            self.covered.add("incidental.significant")
        if desc := self.text_value("incidental.description"):
            return [lead, self.span("incidental.description", desc.rstrip(".")), self.text(".")]
        paths = self.ctx.suggestion.s_reasons if self.ctx.suggestion else ()
        reasons = [span for path in paths if (span := self.s_reason(path))]
        if reasons:
            out = [lead, reasons[0]]
            for span in reasons[1:]:
                out += [self.text("; "), span]
            return [*out, self.text(".")]
        if self.s_modifier():
            asked = self.missing("incidental.description", "mô tả bất thường")
            return [lead, asked, self.text(".")]
        return [lead, self.default("conclusion_other"), self.text(".")]

    def recommendation_lines(
        self, category: tuple[str | None, ReportSpan | None] | None
    ) -> list[ReportLine]:
        path = "recommendation"
        chosen = self.multi(path, self.pack("recommendation"))
        lead = self.text("Khuyến nghị: ")
        value = self.value(path)
        other = isinstance(value, list) and "other" in value
        if chosen or other:
            spans = [self.span(path, _capital("; ".join(chosen)))] if chosen else []
            if other:
                spans += [self.text("; ")] if spans else []
                spans.append(self.missing(path, "khuyến nghị khác"))
            return [ReportLine(spans=[lead, *spans, self.text(".")])]
        code = category[0] if category else None
        if code is None or code not in self.wording.categories:
            return []
        wording, suggestion = self.wording.categories[code], self.ctx.suggestion
        key = suggestion.recommendation if suggestion else None
        text = wording.managements.get(key or "", wording.management)
        self.phrases.setdefault(f"management_{code}", text)
        span = self.default("recommendation", f"management_{code}")
        return [ReportLine(spans=[lead, span, self.text(".")])]

    # -- sections --------------------------------------------------------------
    def technique(self) -> list[ReportLine]:
        tpl = self.ctx.template
        lines = template_lines(tpl.technique, tpl.technique_format)
        path = "exam.dlp_mgy_cm"
        dlp = _number(self.value(path))
        dose = (
            self.span(path, f"{format_number(dlp)} mGy.cm")
            if dlp is not None
            else self.missing(path, "DLP")
        )
        lines.append(ReportLine(spans=[self.text("Tổng liều tia DLP: "), dose]))
        return lines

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
        sections = [
            self.section("diagnosis", diagnosis),
            self.section("technique", self.technique()),
            self.section("description", self.description()),
            self.section("conclusion", self.conclusion()),
        ]
        used = [k for k in self.defaults_in_use if not self._only_in_edited(k, sections)]
        return ReportDocument(sections=sections, defaults_in_use=used)

    def unprinted(self) -> list[str]:
        """Paths with a value that no generated sentence says, in field order."""
        lines = [*self.technique(), *self.description(), *self.conclusion()]
        printed = self.covered | {
            sp.field
            for line in lines
            for sp in line.spans
            if sp.field and sp.status is not SpanStatus.MISSING
        }
        return [
            path
            for path, st in self.ctx.fields.items()
            if path not in printed and self._says_something(path, st.value)
        ]

    def _says_something(self, path: str, value: FieldValue) -> bool:
        parts = path.split(".")
        key = path
        if parts[0] == "nodules" and len(parts) == 3:
            if int(parts[1]) not in self.ctx.nodule_ids:
                return False
            key = f"nodule.{parts[2]}"
        if key in NOT_IN_REPORT or value in (None, "", False) or value == []:
            return False
        if key == "nodule.juxtapleural" and value == "none":
            return False
        return not (isinstance(value, str) and value in _NEUTRAL)

    @staticmethod
    def _only_in_edited(key: str, sections: list[ReportSection]) -> bool:
        for s in sections:
            if s.edited:
                continue
            if any(sp.default_key == key for line in s.lines for sp in line.spans):
                return False
        return True


def render_lung_report(ctx: LungReportContext) -> ReportDocument:
    """Build the four report sections of a Lung-RADS screening report."""
    return _Builder(ctx).document()


def unprinted_fields(ctx: LungReportContext) -> list[str]:
    """Fields with a value the generated report does not say (hand-edited sections left aside).

    The findings column still shows them; a reminder names them so that nothing is lost silently.
    """
    return _Builder(ctx).unprinted()
