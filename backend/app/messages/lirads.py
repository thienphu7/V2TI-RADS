"""LI-RADS texts a physician reads; field labels and management come from the pack ontology."""

# what the codes of `notices` say, of the exam and of an observation (domain/lirads/)
NOTICE_TEXTS: dict[str, str] = {
    "NO_RISK": (
        "Không có yếu tố nguy cơ HCC (xơ gan, viêm gan B mạn, HCC hiện tại hoặc trước đây): không "
        "áp dụng LI-RADS."
    ),
    "EXCLUDED_CAUSE": "Xơ gan do xơ hóa bẩm sinh hoặc bệnh mạch máu gan: không áp dụng LI-RADS.",
    "UNDER_AGE": "Người bệnh dưới 18 tuổi: không áp dụng LI-RADS.",
    "LESION_NOT_DESCRIBED": "Đã đọc là có tổn thương khu trú nhưng chưa mô tả tổn thương nào.",
    "LESION_CONTRADICTED": (
        "Đã đọc là không có tổn thương khu trú nhưng có tổn thương được mô tả; kiểm tra lại."
    ),
    "TREATED": "tổn thương đã điều trị chỉ được mô tả, không xếp mức LI-RADS chẩn đoán.",
    "PROVEN": "tổn thương đã có giải phẫu bệnh không xếp mức LI-RADS.",
    "GROWTH_MEASURED_ABOVE": (
        "hai kích thước và ngày chụp cho thấy tăng đạt ngưỡng, khác lời bác sĩ; đang dùng lời bác "
        "sĩ, hãy kiểm tra lại."
    ),
    "GROWTH_MEASURED_BELOW": (
        "bác sĩ đọc tăng đạt ngưỡng nhưng hai kích thước và ngày chụp cho thấy chưa đạt; đang dùng "
        "lời bác sĩ, hãy kiểm tra lại."
    ),
    "ANCILLARY_UP_POSSIBLE": (
        "có dấu hiệu phụ trợ nghiêng về ác tính: bác sĩ có thể nâng một bậc (không lên LR-5)."
    ),
    "ANCILLARY_DOWN_POSSIBLE": (
        "có dấu hiệu phụ trợ nghiêng về lành tính: bác sĩ có thể hạ một bậc."
    ),
    "ANCILLARY_NOT_APPLIED": (
        "không điều chỉnh được theo dấu hiệu phụ trợ: thiếu dấu hiệu phù hợp, có cả hai loại, hoặc "
        "sẽ lên LR-5."
    ),
}
