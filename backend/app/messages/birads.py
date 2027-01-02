"""BI-RADS texts a physician reads; field labels and management come from the pack ontology."""

# what the codes of `ExamResult.notices` say (domain/birads/checks.py)
NOTICE_TEXTS: dict[str, str] = {
    "LESION_NOT_DESCRIBED": "Đã đọc là có tổn thương tuyến vú nhưng chưa mô tả tổn thương nào.",
    "LESION_CONTRADICTED": (
        "Đã đọc là không có tổn thương tuyến vú nhưng có tổn thương được mô tả; kiểm tra lại."
    ),
    "CATEGORY_1_WITH_FINDING": (
        "BI-RADS 1 là không có gì để mô tả, nhưng có tổn thương được mô tả; kiểm tra lại mức (lành "
        "tính là BI-RADS 2)."
    ),
    "FOUR_WITHOUT_LETTER": "BI-RADS 4 chưa ghi 4A, 4B hay 4C; bổ sung nếu xác định được.",
    "BREAST_ABOVE_EXAM": ("Mức BI-RADS của một bên vú cao hơn mức của cả lần khám; kiểm tra lại."),
}
