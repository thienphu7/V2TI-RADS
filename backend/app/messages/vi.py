"""Physician-facing Vietnamese texts every RADS system uses; its own are in ``<system>.py``."""

MSG: dict[str, str] = {
    "DEFAULTS_UNCONFIRMED": "Đang dùng mô tả mặc định chưa xác nhận: {items}.",
    "SUGGESTIONS_UNCONFIRMED": "{count} thông tin nhận từ giọng nói chưa được xác nhận.",
    "SECTION_EDITED_STALE": "{section} đã sửa tay nên không cập nhật thông tin mới từ giọng nói.",
    "DIAGNOSIS_MISSING": "Chưa có nội dung mục CHẨN ĐOÁN.",
    "OVERRIDE_ORPHANED": (
        "Lựa chọn của bác sĩ ({feature}: {value}) không còn được áp dụng vì câu mô tả nốt đó "
        "đã bị sửa hoặc xóa; chọn lại trên nốt tương ứng nếu cần."
    ),
    "FORM_DRAFT": (
        "Mẫu {form} đang là bản nháp ({version}): chưa được ký báo cáo trên bản triển khai bệnh "
        "viện."
    ),
}

NODULE_LABEL = "Nốt {index}"
NON_MASS_LABEL = "Vùng không tạo khối {index}"
# rationale of a nodule without a TI-RADS level: a non-mass lesion, or any other system's nodule
NOT_SCORED_TEXT = "Vùng không tạo khối: không chấm TI-RADS"

# titles of the report sections, the same for every system
SECTION_TITLES: dict[str, str] = {
    "diagnosis": "CHẨN ĐOÁN",
    "technique": "KỸ THUẬT",
    "description": "MÔ TẢ",
    "conclusion": "KẾT LUẬN",
}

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
