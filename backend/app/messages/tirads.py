"""TI-RADS texts a physician reads; vocabulary and constraint messages come from the ontology."""

from app.forms.tirads import get_ontology
from app.messages.vi import MSG as SHARED_MSG

MSG: dict[str, str] = {
    **SHARED_MSG,
    "MISSING_FEATURE": "{nodule}: chưa mô tả {feature}.",
    "SIZE_MISSING": "{nodule}: chưa có kích thước.",
    "SOURCES_DISAGREE": (
        "{where}{feature}: bộ quy tắc đọc “{rules}”, AI đọc “{slm}”; hãy chọn giá trị đúng."
    ),
    "DENIED_FINDING": (
        "{where}AI đọc {feature} “{value}” nhưng lời đọc phủ định (“{quote}”); đã để trống, hãy "
        "điền giá trị đúng."
    ),
    "LOCATION_MISSING": "{nodule}: chưa rõ vị trí (thùy).",
    "TR_MISMATCH": (
        "{nodule}: TI-RADS bác sĩ đọc ({stated}) khác mức tính theo đặc điểm "
        "({computed}, {points} điểm)."
    ),
    "TR_PHYSICIAN_LEVEL": (
        "{nodule}: báo cáo dùng TI-RADS bác sĩ đọc ({stated}); theo đặc điểm là {computed}."
    ),
    "TR_MISMATCH_PROVISIONAL": (
        "{nodule}: bác sĩ đọc {stated}; mức tạm tính {computed} vì còn thiếu {features}."
    ),
    "FOCI_TYPE_UNSPECIFIED": "{nodule}: có nhắc vôi hóa nhưng chưa rõ loại.",
    "MARKED_UNKNOWN": "{nodule}: {feature} được đánh dấu chưa xác định.",
    "GLAND_SIZE_MISSING": "Chưa có kích thước {lobe}.",
    "LYMPH_NOT_MENTIONED": "Chưa đề cập hạch cổ {side}.",
    "CONCLUSION_NOT_DICTATED": "Chưa đọc kết luận; báo cáo đang dùng kết luận tạo từ dữ liệu.",
    "SEGMENT_MISSING": "{nodule}: chưa rõ vị trí trong thùy (1/3 trên, giữa, dưới hoặc rải rác).",
    "DEFAULTED_FEATURES": (
        "{nodule}: chưa mô tả {features}; đang tính theo mức 'không xác định' của ACR."
    ),
    "ONE_POINT": (
        "{nodule}: tổng 1 điểm (ACR không quy định mức riêng), đang xếp TR2; nên kiểm tra lại."
    ),
    "NON_MASS_INCOMPLETE": "{nodule}: chưa đọc {features}.",
    "NODULE_LARGER_THAN_LOBE": "{nodule}: kích thước lớn hơn {lobe}; kiểm tra lại số đo.",
    "TEMPLATE_HAS_NODULES": "Mẫu '{template}' không dành cho ca có nốt; nên đổi mẫu báo cáo.",
}

# the value of a flag the LLM read as present, in DENIED_FINDING
FLAG_SAID = "có"

# shown in TR_PHYSICIAN_LEVEL when the points do not give a level yet
COMPUTED_LEVEL_UNKNOWN = "chưa đủ đặc điểm để tính"

# The findings column (domain/tirads/layout.py): section tabs, titles and the score strip.
FINDINGS_LAYOUT_TEXT: dict[str, str] = {
    "gland_tab": "Tuyến giáp",
    "gland_short": "TG",
    "gland_title": "Nhu mô tuyến giáp",
    "nodule_tab": "Nốt",
    "nodule_short": "N",
    "nodule_add": "Thêm nốt",
    "nodule_delete": "Xóa nốt",
    "non_mass_tab": "Vùng KTK",
    "non_mass_short": "K",
    "non_mass_title": "Vùng không tạo khối",
    "non_mass_delete": "Xóa vùng",
    "non_mass_score_note": "Không chấm TI-RADS cho vùng này.",
    "other_tab": "Hạch & khác",
    "other_short": "H",
    "other_title": "Hạch cổ và nhận xét khác",
    "impression_label": "Lời kết luận bác sĩ đọc",
    "impression_empty": "Chưa đọc kết luận",
    "impression_note": (
        "KẾT LUẬN trong báo cáo được tạo từ các đặc điểm đã xác nhận; câu bác sĩ đọc về hạch "
        "hoặc nhận xét khác được giữ nguyên."
    ),
    "score_composition": "Thành phần",
    "score_echogenicity": "Hồi âm",
    "score_shape": "Hình dạng",
    "score_margin": "Bờ",
    "score_echogenic_foci": "Ổ tăng âm",
}

_ONTOLOGY = get_ontology()

# Vocabulary comes from the ontology (data/forms/tirads-acr-2017/ontology.yaml); edit it there.
FIELD_LABELS: dict[str, str] = _ONTOLOGY.field_labels()
# one ontology field read on each side: the side is part of what the physician sees
PATH_LABELS: dict[str, str] = {
    "lymph.right.status": "Hạch cổ phải",
    "lymph.right.description": "Mô tả hạch cổ phải",
    "lymph.left.status": "Hạch cổ trái",
    "lymph.left.description": "Mô tả hạch cổ trái",
    "lymph.unsided.description": "Mô tả hạch (chưa rõ bên)",
}
OPTION_LABELS: dict[str, dict[str, str]] = _ONTOLOGY.option_labels()
# ACR TI-RADS lexicon terms shown next to each choice in the explanation widget.
ACR_TERMS: dict[str, dict[str, str]] = _ONTOLOGY.acr_terms()
ACR_REFERENCE = _ONTOLOGY.standard.reference
# Constraint and inference messages are part of the knowledge they explain.
MSG.update({c.id: c.message for c in _ONTOLOGY.constraints})
MSG.update({i.issue: i.message for i in _ONTOLOGY.inferences})

RECOMMENDATION_TEXT: dict[str, str] = {
    "fna": "FNA (kích thước {size} mm ≥ ngưỡng {threshold} mm cho {tr})",
    "fna_always": "FNA (quy định khoa: {reason}, không xét kích thước)",
    "follow_up": (
        "Theo dõi siêu âm (kích thước {size} mm ≥ {threshold} mm cho {tr}; lịch ACR: {schedule})"
    ),
    "none_size": "Không cần FNA hay theo dõi theo ACR ({tr}, {size} mm dưới ngưỡng theo dõi)",
    "none_level": "Không cần FNA theo ACR ({tr})",
    "undetermined_tr": "Chưa xác định được: thiếu đặc điểm để tính TI-RADS",
    "undetermined_size": "Chưa xác định được: thiếu kích thước nốt",
    "undetermined_provisional": (
        "Chưa xác định được: TI-RADS mới tạm tính {tr} (thiếu {features}), mức thật có thể cao hơn"
    ),
}

SIDE_LABELS: dict[str, str] = {"right": "phải", "left": "trái"}
LOBE_LABEL = "thùy {side}"
LEVEL_WITH_POINTS = "{level}, {points} điểm"

# "Where this value came from" labels next to a suggested field (evidence.rule_label)
EVIDENCE: dict[str, str] = {
    "lymph_description": "mô tả hạch",
    "foci_unspecified": "vôi hóa chưa rõ loại",
    "other_description": "mô tả khác",
    "conclusion": "lời kết luận của bác sĩ",
    "inferred": "không nói {feature}, “{phrase}” → suy ra {value}",
}
