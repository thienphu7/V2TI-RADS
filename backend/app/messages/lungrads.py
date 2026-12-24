"""Lung-RADS texts a physician reads; field labels come from the pack ontology."""

# issues of domain/lungrads/checks.py; owner decisions 4 and 5, 2026-12-09
MSG: dict[str, str] = {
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
    "LUNGRADS_NODULES_NOT_DESCRIBED": (
        "Đã đọc số lượng nốt là {count} nhưng chưa mô tả nốt nào; chưa phân loại Lung-RADS được."
    ),
    "LUNGRADS_NODULE_COUNT_MISMATCH": (
        "Số lượng nốt đọc là {count} nhưng có {described} nốt được mô tả; kiểm tra lại."
    ),
    "LUNGRADS_NOT_PRINTED": "Có trong dữ liệu nhưng không in trong báo cáo: {features}.",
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
