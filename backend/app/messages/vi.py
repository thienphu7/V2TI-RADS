"""Physician-facing Vietnamese messages, keyed by issue code, field and option."""

from app.ontology import get_ontology

MSG: dict[str, str] = {
    "MISSING_FEATURE": "{nodule}: chưa mô tả {feature}.",
    "SIZE_MISSING": "{nodule}: chưa có kích thước.",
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
    "DEFAULTS_UNCONFIRMED": "Đang dùng mô tả mặc định chưa xác nhận: {items}.",
    "SUGGESTIONS_UNCONFIRMED": "{count} thông tin nhận từ giọng nói chưa được xác nhận.",
    "CONCLUSION_NOT_DICTATED": "Chưa đọc kết luận; báo cáo đang dùng kết luận tạo từ dữ liệu.",
    "SECTION_EDITED_STALE": "{section} đã sửa tay nên không cập nhật thông tin mới từ giọng nói.",
    "DIAGNOSIS_MISSING": "Chưa có nội dung mục CHẨN ĐOÁN.",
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
    "OVERRIDE_ORPHANED": (
        "Lựa chọn của bác sĩ ({feature}: {value}) không còn được áp dụng vì câu mô tả nốt đó "
        "đã bị sửa hoặc xóa; chọn lại trên nốt tương ứng nếu cần."
    ),
}

# shown in TR_PHYSICIAN_LEVEL when the points do not give a level yet
COMPUTED_LEVEL_UNKNOWN = "chưa đủ đặc điểm để tính"
NODULE_LABEL = "Nốt {index}"
NON_MASS_LABEL = "Vùng không tạo khối {index}"

_ONTOLOGY = get_ontology()

# Vocabulary comes from the ontology (data/ontology/tirads.yaml); edit it there.
FIELD_LABELS: dict[str, str] = _ONTOLOGY.field_labels()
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
    "not_scored": "Vùng không tạo khối: không chấm TI-RADS",
    "undetermined_tr": "Chưa xác định được: thiếu đặc điểm để tính TI-RADS",
    "undetermined_size": "Chưa xác định được: thiếu kích thước nốt",
    "undetermined_provisional": (
        "Chưa xác định được: TI-RADS mới tạm tính {tr} (thiếu {features}), mức thật có thể cao hơn"
    ),
}

SIDE_LABELS: dict[str, str] = {"right": "phải", "left": "trái"}
