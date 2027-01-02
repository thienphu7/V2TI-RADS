"""Words around the findings in the report of a form pack; the findings' own are in the pack."""

PACK_TEXT: dict[str, str] = {
    "history": "Thông tin lâm sàng",
    "describe": "[mô tả?]",
    "ask": "[{label}?]",
    "no": "không",
    "undetermined": "chưa xác định",
    "category": "Phân loại",
    "management": "Khuyến nghị",
    "not_categorized": "không xếp mức {name}",
    "see_lesions": "xem {lesions}",
    "not_applicable": "Không áp dụng {name} cho trường hợp này.",
}
# names of the default sentences, for reminders and the audit trail
PACK_DEFAULT_LABEL = "{title} bình thường"

# reminders; `{where}` is the lesion ("Tổn thương 2: ") or empty
PACK_MSG: dict[str, str] = {
    "CATEGORY_MISMATCH": (
        "{where}{name} bác sĩ đọc ({stated}) khác mức tính theo dữ liệu ({computed}); xác nhận mức "
        "bác sĩ đọc hoặc sửa dữ liệu."
    ),
    "CATEGORY_BY_PHYSICIAN": (
        "{where}báo cáo dùng {name} bác sĩ xác nhận ({stated}); theo dữ liệu là {computed}."
    ),
    "CATEGORY_NOT_CONFIRMED": (
        "{where}{name} {stated} là mức bác sĩ đọc, không có mức tính theo dữ liệu để đối chiếu; "
        "xác nhận trước khi ký."
    ),
    "NORMAL_WITH_LESION": (
        "{section}: ghi là bình thường nhưng có {lesions} ở đó; sửa phần này hoặc vị trí tổn "
        "thương."
    ),
    "CATEGORY_INCOMPLETE": "{where}chưa có {features}; chưa xếp mức {name} được.",
    "NEGATED_QUOTE": (
        "{where}AI ghi “{feature}” nhưng câu trích là lời phủ định (“{quote}”); đã để trống giá "
        "trị này, hãy kiểm tra và điền nếu cần."
    ),
    "CENTIMETRES_KEPT": (
        "{features}: bác sĩ đọc theo cm nhưng giá trị có thể chưa đổi ra mm; kiểm tra lại."
    ),
    "AWAITING_REVIEW": "Mức {name} dựa trên cách đọc chờ bác sĩ duyệt ({features}).",
    "NOT_PRINTED": "Có trong dữ liệu nhưng không in trong báo cáo: {features}.",
}

PACK_LAYOUT_TEXT: dict[str, str] = {
    "exam_tab": "Thông tin ca",
    "exam_short": "TT",
    "exam_title": "Thông tin lâm sàng và kỹ thuật",
    "organs_tab": "Hình ảnh",
    "organs_short": "HA",
    "organs_title": "Các cơ quan và cấu trúc",
    "lesion_add": "Thêm {name}",
    "lesion_delete": "Xóa {name}",
    "conclusion_tab": "Kết luận",
    "conclusion_short": "KL",
    "conclusion_title": "Kết luận và khuyến nghị",
    "conclusion_none": "kết luận bình thường",
}
AXIS_LABELS: dict[str, str] = {
    "long_mm": "Dài",
    "short_mm": "Ngắn",
    "length_mm": "Dài",
    "width_mm": "Ngang",
    "height_mm": "Cao",
    "ap_mm": "Trước-sau",
}
