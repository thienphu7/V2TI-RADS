"""Physician-facing Vietnamese messages, keyed by issue code, field and option."""

from app.forms.tirads import get_ontology

MSG: dict[str, str] = {
    "MISSING_FEATURE": "{nodule}: chưa mô tả {feature}.",
    "SIZE_MISSING": "{nodule}: chưa có kích thước.",
    "SOURCES_DISAGREE": (
        "{where}{feature}: bộ quy tắc đọc “{rules}”, AI đọc “{slm}”; hãy chọn giá trị đúng."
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
    # Lung-RADS (domain/lungrads/checks.py); owner decisions 4 and 5, 2026-12-09
    "LUNGRADS_MISMATCH": (
        "Lung-RADS bác sĩ đọc ({stated}) khác mức tính theo dữ liệu ({computed}); xác nhận mức "
        "bác sĩ đọc hoặc sửa dữ liệu."
    ),
    "LUNGRADS_MISMATCH_PROVISIONAL": (
        "Lung-RADS bác sĩ đọc {stated}; mức tạm tính {computed} vì còn thiếu {features}."
    ),
    "LUNGRADS_PHYSICIAN_CATEGORY": (
        "Báo cáo dùng Lung-RADS bác sĩ xác nhận ({stated}); theo dữ liệu là {computed}."
    ),
    "LUNGRADS_NODULE_MISMATCH": (
        "{nodule}: Lung-RADS bác sĩ đọc ({stated}) khác mức tính ({computed})."
    ),
    "LUNGRADS_INCOMPLETE": "{where}chưa có {features}; chưa phân loại Lung-RADS đầy đủ.",
    "LUNGRADS_NOT_APPLICABLE": (
        "Bệnh nhân đã chẩn đoán ung thư phổi: không phân loại Lung-RADS (ACR note 16)."
    ),
    "LUNGRADS_SUGGEST_0": (
        "Có tổn thương nghĩ tới viêm nhiễm: có thể xếp Lung-RADS 0 (CLVT liều thấp sau 1-3 "
        "tháng); bác sĩ quyết định."
    ),
    "LUNGRADS_SUGGEST_S": (
        "Có phát hiện có thể có ý nghĩa ngoài ung thư phổi ({features}): cân nhắc thêm S; bác sĩ "
        "quyết định."
    ),
    "LUNGRADS_SUGGEST_4X": (
        "{nodule}: mức {category} kèm đặc điểm tăng nghi ngờ; có thể nâng lên 4X, bác sĩ xác nhận."
    ),
    "FORM_DRAFT": (
        "Mẫu {form} đang là bản nháp ({version}): chưa được ký báo cáo trên bản triển khai bệnh "
        "viện."
    ),
}

# shown in TR_PHYSICIAN_LEVEL when the points do not give a level yet
COMPUTED_LEVEL_UNKNOWN = "chưa đủ đặc điểm để tính"
NODULE_LABEL = "Nốt {index}"
NON_MASS_LABEL = "Vùng không tạo khối {index}"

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

# The Lung-RADS findings column (domain/lungrads/layout.py); field labels come from the pack
# ontology (data/forms/lungrads-2022/ontology.yaml).
LUNG_LAYOUT_TEXT: dict[str, str] = {
    "exam_tab": "Thông tin ca",
    "exam_short": "TT",
    "exam_title": "Thông tin lâm sàng và kỹ thuật",
    "lungs_tab": "Phổi",
    "lungs_short": "P",
    "lungs_title": "Nhu mô phổi",
    "nodule_tab": "Nốt",
    "nodule_short": "N",
    "nodule_add": "Thêm nốt",
    "nodule_delete": "Xóa nốt",
    "airway_cyst_tab": "Đường thở / Nang",
    "airway_cyst_short": "ĐT",
    "airway_cyst_title": "Nốt đường thở và nang phổi",
    "extrapulmonary_tab": "Ngoài phổi",
    "extrapulmonary_short": "NP",
    "extrapulmonary_title": "Các cơ quan ngoài phổi và phát hiện có ý nghĩa (S)",
    "conclusion_tab": "Kết luận",
    "conclusion_short": "KL",
    "conclusion_title": "Kết luận và khuyến nghị",
}
# axes of a Lung-RADS size (ACR note 4: long and short axis)
LUNG_AXIS_LABELS: dict[str, str] = {"long_mm": "Dài", "short_mm": "Ngắn"}

_ONTOLOGY = get_ontology()

# Vocabulary comes from the ontology (data/ontology/tirads.yaml); edit it there.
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
    "not_scored": "Vùng không tạo khối: không chấm TI-RADS",
    "undetermined_tr": "Chưa xác định được: thiếu đặc điểm để tính TI-RADS",
    "undetermined_size": "Chưa xác định được: thiếu kích thước nốt",
    "undetermined_provisional": (
        "Chưa xác định được: TI-RADS mới tạm tính {tr} (thiếu {features}), mức thật có thể cao hơn"
    ),
}

# titles of the report sections, the same for every system
SECTION_TITLES: dict[str, str] = {
    "diagnosis": "CHẨN ĐOÁN",
    "technique": "KỸ THUẬT",
    "description": "MÔ TẢ",
    "conclusion": "KẾT LUẬN",
}

SIDE_LABELS: dict[str, str] = {"right": "phải", "left": "trái"}
LOBE_LABEL = "thùy {side}"
LEVEL_WITH_POINTS = "{level}, {points} điểm"

# Audit trail of a case (GET /reports/{id}/events), keyed by event. Values shorter than the
# physician typed are cut by the caller, never here.
AUDIT: dict[str, str] = {
    "created": "Tạo ca mới",
    "updated": "Cập nhật",
    "update_undo_switch": "hoàn tác tự đổi mẫu",
    "update_template": "đổi mẫu báo cáo: {template}",
    "update_order": "cập nhật thông tin chỉ định",
    "update_doctor": "cập nhật bác sĩ",
    "update_typist": "cập nhật thư ký",
    "update_history": "cập nhật tiền sử",
    "template_switched": "Tự đổi mẫu báo cáo: {template} (phát hiện nhân)",
    "template_frozen": (
        "Cố định mẫu báo cáo “{template}” theo phiên bản hiện có "
        "(báo cáo hoàn tất trước khi lưu bản sao mẫu)"
    ),
    "extraction_frozen": (
        "Cố định kết quả đọc transcript theo quy tắc hiện có "
        "(báo cáo hoàn tất trước khi lưu bản sao kết quả đọc)"
    ),
    "view_frozen": (
        "Cố định điểm, mức TI-RADS, khuyến nghị và nội dung báo cáo theo quy tắc hiện có "
        "(báo cáo hoàn tất trước khi lưu bản đã ký)"
    ),
    "segment_added": "Thêm câu từ {source}: “{text}”",
    "source_asr": "giọng nói",
    "source_typed": "nhập tay",
    "segment_edited": "Sửa transcript: “{old}” → “{new}”",
    "segment_deleted": "Xóa một câu transcript",
    "voice_profile": "Đọc theo hồ sơ giọng “{name}” (phiên bản {version})",
    "nodule_added": "Thêm nốt thủ công",
    "nodule_removed": "Xóa {nodule}",
    "override": "Bác sĩ chọn {field}: {value}",
    "override_suggested": " (hệ thống đề xuất: {value})",
    "override_cleared": "Bỏ lựa chọn của bác sĩ: {path}",
    "value_unknown": "chưa xác định",
    "confirmed_suggestions": "Xác nhận {count} thông tin từ giọng nói",
    "confirmed_defaults": "Xác nhận mô tả mặc định: {items}",
    "diagnosis_edited": "Sửa CHẨN ĐOÁN",
    "section_edited": "Sửa tay mục {section}",
    "section_restored": "Khôi phục mục {section} tự động",
    "finalized": "Hoàn tất báo cáo (còn {warnings} cảnh báo)",
    "reopened": "Mở lại báo cáo để chỉnh sửa",
    "printed": "In báo cáo",
    "slm_extracted": "AI {model} đọc lời bác sĩ: {result}",
    "slm_discarded": (
        "AI {model} đọc xong sau khi báo cáo đã hoàn tất ({result}); kết quả không được dùng"
    ),
    "slm_error": "lỗi {code}",
    "slm_done": "xong sau {seconds:g} s",
}

# ASR engines in the dictation panel (GET /asr/engines)
ASR_ENGINE: dict[str, str] = {
    "fast_label": "Nhanh (Zipformer)",
    "accurate_label": "Tối ưu (ElevenLabs)",
    "cloud_failed": (
        "Không chuyển được giọng nói qua máy chủ đám mây và máy này không có bộ nhận diện "
        "dự phòng. Vui lòng đọc lại."
    ),
    "missing_package": "Chưa cài {package} (uv sync --extra asr)",
    "not_configured": "Chưa cấu hình {setting}",
    "model_not_found": "Không thấy {file} tại {path}",
    "not_offered": "Chế độ này không có trên bản triển khai này",
}

# "Where this value came from" labels next to a suggested field (evidence.rule_label)
EVIDENCE: dict[str, str] = {
    "lymph_description": "mô tả hạch",
    "foci_unspecified": "vôi hóa chưa rõ loại",
    "other_description": "mô tả khác",
    "conclusion": "lời kết luận của bác sĩ",
    "inferred": "không nói {feature}, “{phrase}” → suy ra {value}",
}
