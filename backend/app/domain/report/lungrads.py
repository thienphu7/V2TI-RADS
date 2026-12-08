"""Render a Lung-RADS (low-dose chest CT screening) report body from field values.

The Lung-RADS counterpart of ``render.py``: the same input type (``FieldState`` per path), the
same output (``ReportDocument`` with provenance on every span) and the same rules about
defaults. A default phrase describes a normal finding the physician did not dictate and stays
marked until confirmed, because "not mentioned" is not "normal".

Wording, block order and labels follow the department's three sample reports and its
Vietnamese form (docs/lungrads-report.md). This module only writes text. The Lung-RADS
category is either the physician's (``impression.category``) or the engine's suggestion passed
in ``LungRadsSuggestion``; the physician's choice is the one printed, as for TI-RADS.

Field paths follow the pack ontology (data/forms/lungrads-2022/ontology.yaml): ``exam.*``,
``lungs.*``, ``airway.*``, ``cyst.*``, the organ groups, and ``nodules.<id>.<field>`` for
each nodule.
"""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from app.domain.dictation.text import format_number
from app.domain.report.lungrads_template import (
    LungBlockType,
    LungReportTemplate,
    LungTemplateBlock,
)
from app.schemas.assessment import (
    ReportDocument,
    ReportLine,
    ReportSection,
    ReportSpan,
    SpanStatus,
)
from app.schemas.findings import FieldState, FieldStatus, FieldValue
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
SECTION_TITLES = {
    "diagnosis": "CHẨN ĐOÁN",
    "technique": "KỸ THUẬT",
    "description": "MÔ TẢ",
    "conclusion": "KẾT LUẬN",
}

# Report phrases per value. They repeat the `report` entries of the pack ontology
# (data/forms/lungrads-2022/ontology.yaml); once that pack is on develop they are read from it
# (docs/lungrads-report.md, "Follow-ups").
ATTENUATION_TEXT = {"solid": "đặc", "part_solid": "bán đặc", "ground_glass": "kính mờ"}
LOBE_TEXT = {
    "right_upper": "thùy trên phổi phải",
    "right_middle": "thùy giữa phổi phải",
    "right_lower": "thùy dưới phổi phải",
    "left_upper": "thùy trên phổi trái",
    "lingula": "thùy lưỡi phổi trái",
    "left_lower": "thùy dưới phổi trái",
}
SHAPE_2D_TEXT = {
    "round": "hình tròn",
    "oval": "hình bầu dục",
    "lentiform": "hình thấu kính",
    "triangular": "hình tam giác",
    "lobular": "dạng đa thùy",
}
SHAPE_3D_TEXT = {"spherical": "hình cầu", "flat": "dạng dẹt"}
MARGIN_TEXT = {
    "smooth": "bờ đều",
    "irregular": "bờ không đều",
    "spiculated": "bờ tua gai",
    "ill_defined": "bờ không rõ",
}
FAT_TEXT = {"absent": "không chứa mỡ", "present": "có chứa mỡ"}
CALCIFICATION_TEXT = {
    "none": "không vôi hóa",
    "benign": "vôi hóa dạng lành tính",
    "nonspecific": "vôi hóa không đặc hiệu",
}
CALCIFICATION_PATTERN_TEXT = {
    "diffuse": "lan tỏa",
    "central": "trung tâm",
    "laminar": "dạng lá",
    "popcorn": "dạng bỏng ngô",
    "punctate": "dạng chấm",
    "eccentric": "lệch tâm",
    "amorphous": "vô định hình",
}
JUXTAPLEURAL_TEXT = {
    "perifissural": "nằm cạnh rãnh liên thùy",
    "costal_pleura": "nằm sát màng phổi thành",
    "mediastinal_pleura": "nằm sát màng phổi trung thất",
}
EVOLUTION_TEXT = {
    "stable": "ổn định so với phim đối chiếu",
    "new": "mới xuất hiện so với phim đối chiếu",
    "growing": "tăng kích thước so với phim đối chiếu",
    "slow_growing": "tăng kích thước chậm qua nhiều lần chụp",
    "decreasing": "giảm kích thước so với phim đối chiếu",
}
OTHER_LUNG_TEXT = {
    "emphysema": "giãn phế nang",
    "infection": "tổn thương nghĩ tới viêm nhiễm",
    "interstitial_lung_disease": "tổn thương dạng bệnh phổi kẽ",
    "fibrosis": "xơ hóa",
}
AIRWAY_TEXT = {
    "subsegmental": "nốt trong lòng phế quản dưới phân thùy",
    "segmental_or_proximal": "nốt trong lòng khí - phế quản từ phân thùy trở lên",
}
CYST_TEXT = {
    "thin_walled": "nang thành mỏng",
    "thick_walled": "nang thành dày",
    "multilocular": "nang đa thùy có vách",
}
PLEURA_TEXT = {
    "effusion": "tràn dịch màng phổi",
    "pneumothorax": "tràn khí màng phổi",
    "calcification": "vôi hóa màng phổi",
    "mass": "khối màng phổi",
}
LYMPH_TEXT = {"present": "có hạch bất thường trung thất, rốn phổi"}
HEART_TEXT = {"abnormal": "có bất thường"}
GREAT_VESSELS_TEXT = {
    "normal": "động mạch chủ và thân chung động mạch phổi không thấy giãn",
    "enlarged": "giãn động mạch chủ / thân chung động mạch phổi",
}
CORONARY_TEXT = {"mild": "mức độ nhẹ", "moderate": "mức độ vừa", "severe": "mức độ nặng"}
ESOPHAGUS_TEXT = {"abnormal": "có bất thường"}
BONES_TEXT = {"degenerative": "biến đổi thoái hóa", "suspicious": "tổn thương xương nghi ngờ"}
SOFT_TISSUE_TEXT = {
    "mass": "có khối phần mềm",
    "axillary_lymphadenopathy": "có hạch bất thường hố nách",
}
BREAST_TEXT = {"mass": "có khối"}
NECK_BASE_TEXT = {"abnormal": "có bất thường"}
ADRENAL_TEXT = {"mass": "có khối"}
RECOMMENDATION_TEXT = {
    "annual_ldct": "CLVT liều thấp sàng lọc sau 12 tháng",
    "ldct_6m": "CLVT liều thấp sau 6 tháng",
    "ldct_3m": "CLVT liều thấp sau 3 tháng",
    "ldct_1_3m": "CLVT liều thấp sau 1-3 tháng",
    "ldct_1m": "CLVT liều thấp sau 1 tháng",
    "pet_ct": "PET/CT",
    "diagnostic_ct": "CLVT ngực chẩn đoán có hoặc không tiêm thuốc cản quang",
    "tissue_sampling": "sinh thiết",
    "clinical_referral": "chuyển khám chuyên khoa",
    "comparison_prior": "đối chiếu phim chụp cũ",
}
# Conclusion wording of the department's Vietnamese form, by category.
CATEGORY_TEXT = {
    "0": "Chưa hoàn chỉnh",
    "1": "Không có nốt nhu mô phổi",
    "2": "Nốt có đặc điểm lành tính",
    "3": "Nốt nghi ngờ hoặc không xác định",
    "4A": "Nốt nghi ngờ hoặc không xác định",
    "4B": "Nốt nghi ngờ hoặc không xác định",
    "4X": "Nốt nghi ngờ hoặc không xác định",
}
# Category 1 also covers nodules with benign calcification or fat (ACR v2022); the form's
# "no nodule" wording would then contradict the description.
CATEGORY_1_WITH_NODULES = "Nốt có đặc điểm lành tính điển hình"
# Default management by category (ACR Lung-RADS v2022), printed until the physician picks.
MANAGEMENT_TEXT = {
    "0": (
        "Đối chiếu phim CLVT ngực cũ hoặc chụp bổ sung; nếu nghi viêm nhiễm: CLVT liều thấp "
        "sau 1-3 tháng"
    ),
    "1": "Tiếp tục sàng lọc CLVT liều thấp sau 12 tháng",
    "2": "Tiếp tục sàng lọc CLVT liều thấp sau 12 tháng",
    "3": "CLVT liều thấp sau 6 tháng",
    "4A": (
        "CLVT liều thấp sau 3 tháng; có thể cân nhắc PET/CT nếu nốt đặc hoặc thành phần đặc ≥ 8 mm"
    ),
    "4B": (
        "CLVT ngực chẩn đoán có hoặc không tiêm thuốc cản quang; có thể cân nhắc PET/CT nếu nốt "
        "đặc hoặc thành phần đặc ≥ 8 mm; sinh thiết; và/hoặc chuyển khám chuyên khoa"
    ),
    "4X": (
        "CLVT ngực chẩn đoán có hoặc không tiêm thuốc cản quang; có thể cân nhắc PET/CT nếu nốt "
        "đặc hoặc thành phần đặc ≥ 8 mm; sinh thiết; và/hoặc chuyển khám chuyên khoa"
    ),
}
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


@dataclass(frozen=True)
class LungReportContext:
    """Everything the lung renderer needs; all derived, nothing stored."""

    template: LungReportTemplate
    order: Order
    fields: Mapping[str, FieldState]
    nodule_ids: Sequence[int]
    suggestion: LungRadsSuggestion | None = None
    section_edits: Mapping[str, str] = field(default_factory=dict)
    confirmed_defaults: Collection[str] = ()


def mean_diameter_mm(long_axis: float, short_axis: float) -> float:
    """ACR note 4: mean of long and short axis, rounded half up to one decimal."""
    mean = (Decimal(str(long_axis)) + Decimal(str(short_axis))) / 2
    return float(mean.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def dims_list(value: FieldValue) -> list[float]:
    """Dimensions present in a dims value, in order."""
    if not isinstance(value, dict):
        return []
    return [float(v) for k in ("length_mm", "width_mm", "ap_mm") if (v := value.get(k)) is not None]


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

    def organ(
        self,
        block: LungTemplateBlock,
        key: str,
        status_path: str,
        table: Mapping[str, str],
        normal: Collection[str] = ("normal", "none", "absent"),
        description_path: str | None = None,
    ) -> list[ReportLine]:
        """A one-sentence organ block: dictated description, else status phrase, else default."""
        if description_path and (desc := self.text_value(description_path)):
            return [self.line(block, [self.span(description_path, desc.rstrip("."))])]
        status = self.value(status_path)
        if isinstance(status, str) and status not in normal:
            phrase = table.get(status)
            if phrase:
                return [self.line(block, [self.span(status_path, phrase)])]
        if isinstance(status, str) and status in normal:
            return [self.line(block, [self.span(status_path, self.phrases[key])])]
        return [self.line(block, [self.default(key)])]

    # -- description -----------------------------------------------------------
    def description(self) -> list[ReportLine]:
        lines: list[ReportLine] = []
        for block in self.ctx.template.blocks:
            if block.enabled:
                lines.extend(self.block(block))
        return lines

    def block(self, block: LungTemplateBlock) -> list[ReportLine]:
        t = block.type
        if t is LungBlockType.COMPARISON:
            return [ReportLine(spans=self.comparison_spans())]
        if t is LungBlockType.LUNGS_AIRWAYS:
            return self.lungs(block)
        if t is LungBlockType.PLEURA:
            return self.pleura(block)
        if t is LungBlockType.LYMPH_NODES:
            return self.organ(
                block,
                "lymph_nodes",
                "lymph.mediastinal_hilar",
                LYMPH_TEXT,
                description_path="lymph.description",
            )
        if t is LungBlockType.HEART:
            return self.organ(block, "heart", "heart.status", HEART_TEXT)
        if t is LungBlockType.GREAT_VESSELS:
            return self.great_vessels(block)
        if t is LungBlockType.CORONARY:
            return self.coronary(block)
        if t is LungBlockType.ESOPHAGUS:
            return self.organ(block, "esophagus", "esophagus.status", ESOPHAGUS_TEXT)
        if t is LungBlockType.BONES:
            return self.organ(
                block, "bones", "bones.status", BONES_TEXT, description_path="bones.description"
            )
        if t is LungBlockType.SOFT_TISSUE:
            return self.organ(block, "soft_tissue", "soft_tissue.status", SOFT_TISSUE_TEXT)
        if t is LungBlockType.BREAST:
            return self.organ(block, "breast", "breast.status", BREAST_TEXT)
        if t is LungBlockType.NECK_BASE:
            return self.organ(block, "neck_base", "neck_base.status", NECK_BASE_TEXT)
        if t is LungBlockType.ADRENAL:
            return self.organ(block, "adrenal", "adrenal.status", ADRENAL_TEXT)
        if t is LungBlockType.UPPER_ABDOMEN:
            desc = self.text_value("upper_abdomen.description")
            if not desc:
                return []
            return [self.line(block, [self.span("upper_abdomen.description", desc.rstrip("."))])]
        if t is LungBlockType.DEVICES:
            return self.organ(
                block, "devices", "devices.status", {}, description_path="devices.description"
            )
        if t is LungBlockType.CUSTOM and block.text:
            return [ReportLine(spans=[self.text(block.text)])]
        return []

    def comparison_spans(self) -> list[ReportSpan]:
        path = "exam.comparison"
        v = self.value(path)
        if v == "available":
            date_path = "exam.comparison_date"
            date = self.text_value(date_path)
            when = self.span(date_path, date) if date else self.missing(date_path, "ngày phim")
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
        findings = [ReportLine(spans=self.nodule_sentence(nid)) for nid in self.ctx.nodule_ids]
        findings += self.cyst_lines()
        findings += self.other_lung_lines()
        airway = self.airway_line()
        airway_finding = self.value("airway.nodule") in AIRWAY_TEXT
        if airway_finding and airway is not None:
            findings.append(airway)
        body: list[ReportLine]
        if not findings:
            # the normal sentence already says the airways are normal
            body = [ReportLine(spans=[self.default("lungs_normal"), self.text(".")])]
        else:
            body = [*findings, ReportLine(spans=[self.default("lungs_rest"), self.text(".")])]
            if not airway_finding:
                body.append(airway or ReportLine(spans=[self.default("airway"), self.text(".")]))
        if not block.label:
            return body
        heading = self.text(f"{block.label}:")
        if len(body) == 1:
            return [ReportLine(spans=[heading, self.text(" "), *body[0].spans])]
        return [ReportLine(spans=[heading]), *body]

    def other_lung_lines(self) -> list[ReportLine]:
        desc = self.text_value("lungs.other_description")
        if desc:
            span = self.span("lungs.other_description", _capital(desc.rstrip(".")))
            return [ReportLine(spans=[span, self.text(".")])]
        found = self.multi("lungs.other_findings", OTHER_LUNG_TEXT)
        if not found:
            return []
        span = self.span("lungs.other_findings", ", ".join(found))
        return [ReportLine(spans=[self.text("Ghi nhận "), span, self.text(".")])]

    def airway_line(self) -> ReportLine | None:
        path = "airway.nodule"
        v = self.value(path)
        if v == "none":
            return ReportLine(spans=[self.span(path, self.phrases["airway"]), self.text(".")])
        phrase = self.choice(path, AIRWAY_TEXT)
        if phrase is None:
            return None
        spans = [self.span(path, _capital(phrase))]
        if desc := self.text_value("airway.description"):
            spans += [self.text(", "), self.span("airway.description", desc.rstrip("."))]
        return ReportLine(spans=[*spans, self.text(".")])

    def cyst_lines(self) -> list[ReportLine]:
        phrase = self.choice("cyst.type", CYST_TEXT)
        if phrase is None:
            return []
        spans = [self.span("cyst.type", _capital(phrase))]
        lobe = self.choice("cyst.lobe", LOBE_TEXT)
        if lobe:
            spans += [self.text(" "), self.span("cyst.lobe", lobe)]
        if desc := self.text_value("cyst.description"):
            spans += [self.text(", "), self.span("cyst.description", desc.rstrip("."))]
        return [ReportLine(spans=[*spans, self.text(".")])]

    # -- nodules ---------------------------------------------------------------
    def nodule_mean(self, nid: int) -> tuple[float | None, str]:
        """Mean diameter and the path it comes from (dictated, else from the two axes)."""
        p = f"nodules.{nid}"
        dictated = _number(self.value(f"{p}.mean_diameter_mm"))
        if dictated is not None:
            return dictated, f"{p}.mean_diameter_mm"
        dims = dims_list(self.value(f"{p}.size"))
        if len(dims) >= 2:
            return mean_diameter_mm(max(dims[:2]), min(dims[:2])), f"{p}.size"
        if len(dims) == 1:
            return dims[0], f"{p}.size"
        return None, f"{p}.size"

    def nodule_noun(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        mean, _ = self.nodule_mean(nid)
        noun = "Khối" if mean is not None and mean >= MASS_MIN_MM else "Nốt"
        att = self.choice(f"{p}.attenuation", ATTENUATION_TEXT)
        att_span = (
            self.span(f"{p}.attenuation", att)
            if att
            else self.missing(f"{p}.attenuation", "tỷ trọng")
        )
        lobe = self.choice(f"{p}.lobe", LOBE_TEXT)
        lobe_span = self.span(f"{p}.lobe", lobe) if lobe else self.missing(f"{p}.lobe", "vị trí")
        return [self.text(f"{noun} "), att_span, self.text(" "), lobe_span]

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
        else:
            out = [self.text(", kích thước "), self.missing(f"{p}.size", "kích thước")]
        if self.value(f"{p}.attenuation") == "part_solid":
            solid = _number(self.value(f"{p}.solid_component_mm"))
            spath = f"{p}.solid_component_mm"
            out.append(self.text(", phần đặc ~ "))
            out.append(
                self.span(spath, f"{format_number(solid)} mm")
                if solid is not None
                else self.missing(spath, "phần đặc")
            )
        volume = _number(self.value(f"{p}.volume_mm3"))
        if volume is not None:
            out += [
                self.text(", thể tích ~ "),
                self.span(f"{p}.volume_mm3", f"{volume:.0f} mm³"),
            ]
        return out

    def feature_spans(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        out: list[ReportSpan] = []
        for name, table in (
            ("juxtapleural", JUXTAPLEURAL_TEXT),
            ("shape_2d", SHAPE_2D_TEXT),
            ("shape_3d", SHAPE_3D_TEXT),
            ("margin", MARGIN_TEXT),
        ):
            phrase = self.choice(f"{p}.{name}", table)
            if phrase:
                out += [self.text(", "), self.span(f"{p}.{name}", phrase)]
        calc = self.choice(f"{p}.calcification", CALCIFICATION_TEXT)
        patterns = self.multi(f"{p}.calcification_pattern", CALCIFICATION_PATTERN_TEXT)
        if calc:
            out += [self.text(", "), self.span(f"{p}.calcification", calc)]
        if patterns:
            kinds = ", ".join(patterns)
            prefix = " (" if calc else ", vôi hóa "
            out += [self.text(prefix), self.span(f"{p}.calcification_pattern", kinds)]
            if calc:
                out.append(self.text(")"))
        fat = self.choice(f"{p}.fat", FAT_TEXT)
        if fat:
            out += [self.text(", "), self.span(f"{p}.fat", fat)]
        if self.value(f"{p}.cavitary") is True:
            out += [self.text(", "), self.span(f"{p}.cavitary", "có hang")]
        if desc := self.text_value(f"{p}.other_description"):
            out += [self.text(", "), self.span(f"{p}.other_description", desc.rstrip("."))]
        return out

    def evolution_spans(self, nid: int) -> list[ReportSpan]:
        p = f"nodules.{nid}"
        evo = self.value(f"{p}.evolution")
        phrase = EVOLUTION_TEXT.get(evo) if isinstance(evo, str) else None
        if phrase:
            out = [self.text(f" {DASH} "), self.span(f"{p}.evolution", phrase)]
            prior = dims_list(self.value(f"{p}.prior_size"))
            if prior:
                text = " x ".join(format_number(d) for d in prior) + " mm"
                out += [self.text(" (trước ~ "), self.span(f"{p}.prior_size", text), self.text(")")]
            return out
        if evo is None and self.value("exam.comparison") == "available":
            return [self.text(f" {DASH} "), self.missing(f"{p}.evolution", "diễn biến")]
        return []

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
            self.text("."),
        ]

    # -- other organs ----------------------------------------------------------
    def pleura(self, block: LungTemplateBlock) -> list[ReportLine]:
        if desc := self.text_value("pleura.description"):
            return [self.line(block, [self.span("pleura.description", desc.rstrip("."))])]
        status = self.value("pleura.status")
        found = self.multi("pleura.findings", PLEURA_TEXT)
        if found:
            return [self.line(block, [self.span("pleura.findings", ", ".join(found))])]
        if status == "normal":
            return [self.line(block, [self.span("pleura.status", self.phrases["pleura"])])]
        if status == "abnormal":
            return [self.line(block, [self.missing("pleura.findings", "bất thường màng phổi")])]
        return [self.line(block, [self.default("pleura")])]

    def great_vessels(self, block: LungTemplateBlock) -> list[ReportLine]:
        lines = self.organ(block, "great_vessels", "aorta.status", GREAT_VESSELS_TEXT)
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
        grade = self.choice(path, CORONARY_TEXT)
        if grade:
            spans = [self.text("Vôi hóa động mạch vành "), self.span(path, grade)]
            if desc := self.text_value("coronary.description"):
                spans += [self.text(" ("), self.span("coronary.description", desc), self.text(")")]
            lines = [ReportLine(spans=[*spans, self.text(".")])]
        elif self.value(path) == "none":
            lines = [self.line(block, [self.span(path, self.phrases["coronary"])])]
        else:
            lines = [self.line(block, [self.default("coronary")])]
        if desc := self.text_value("valve.description"):
            span = self.span("valve.description", _capital(desc.rstrip(".")))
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
            lines.extend(self.recommendation_lines(None))
            return lines
        for nid in self.ctx.nodule_ids:
            lines.append(ReportLine(spans=self.nodule_conclusion(nid)))
        if not self.ctx.nodule_ids:
            lines.append(ReportLine(spans=[self.default("conclusion_normal"), self.text(".")]))
        if free:
            lines.extend(self.free_lines("impression.other", free))
        category = self.category()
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
                self.span(f"{p}.calcification", CALCIFICATION_TEXT["benign"]),
            ]
        return [*spans, *self.evolution_spans(nid), self.text(".")]

    def category(self) -> tuple[str | None, ReportSpan | None]:
        """Printed category: the physician's, else the engine's suggestion (marked suggested)."""
        path = "impression.category"
        v = self.value(path)
        if isinstance(v, str) and v in CATEGORY_TEXT:
            return v, None
        suggestion = self.ctx.suggestion
        if suggestion and suggestion.category in CATEGORY_TEXT:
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
        lead = CATEGORY_TEXT[code]
        if code == "1" and self.ctx.nodule_ids:
            lead = CATEGORY_1_WITH_NODULES
        label = f"{code}S" if self.s_modifier() else code
        level = (
            suggested.model_copy(update={"text": label}) if suggested else self.span(path, label)
        )
        return [
            self.text(f"{lead} {DASH} phân loại Lung-RADS "),
            level,
            self.text(f" {DASH} {self.phrases['category_version']}."),
        ]

    def other_significant(self) -> list[ReportSpan]:
        lead = self.text("Các bất thường có ý nghĩa khác: ")
        if desc := self.text_value("incidental.description"):
            return [lead, self.span("incidental.description", desc.rstrip(".")), self.text(".")]
        return [lead, self.default("conclusion_other"), self.text(".")]

    def recommendation_lines(
        self, category: tuple[str | None, ReportSpan | None] | None
    ) -> list[ReportLine]:
        path = "recommendation"
        chosen = self.multi(path, RECOMMENDATION_TEXT)
        lead = self.text("Khuyến nghị: ")
        if chosen:
            text = "; ".join(chosen)
            return [ReportLine(spans=[lead, self.span(path, _capital(text)), self.text(".")])]
        code = category[0] if category else None
        if code is None or code not in MANAGEMENT_TEXT:
            return []
        self.phrases.setdefault(f"management_{code}", MANAGEMENT_TEXT[code])
        span = self.default("recommendation", f"management_{code}")
        return [ReportLine(spans=[lead, span, self.text(".")])]

    # -- sections --------------------------------------------------------------
    def technique(self) -> list[ReportLine]:
        lines = [ReportLine(spans=[self.text(self.ctx.template.technique)])]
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
            lines = [
                ReportLine(spans=[ReportSpan(text=t, status=SpanStatus.EDITED)])
                for t in edited.splitlines()
            ]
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
