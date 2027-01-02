"""PI-RADS texts a physician reads; field labels come from the pack ontology."""

# what the codes of `ExamResult.notices` say (domain/pirads/assess.py)
NOTICE_TEXTS: dict[str, str] = {
    "PRIOR_TREATMENT": (
        "Người bệnh đã điều trị ung thư tiền liệt tuyến: PI-RADS v2.1 không dùng để đánh giá sau "
        "điều trị."
    ),
    "STAGING_ONLY": (
        "Không đánh giá được cả DWI và DCE: không xếp mức PI-RADS, phim chỉ dùng để đánh giá giai "
        "đoạn."
    ),
    "T2W_NOT_EVALUABLE": (
        "Không đánh giá được T2W của tổn thương cần điểm T2W: không có bảng để xếp mức."
    ),
    "LESION_NOT_DESCRIBED": "Đã đọc là có tổn thương nghi ngờ nhưng chưa mô tả tổn thương nào.",
    "LESION_CONTRADICTED": (
        "Đã đọc là không có tổn thương nghi ngờ nhưng có tổn thương được mô tả; kiểm tra lại."
    ),
    "MORE_THAN_FOUR": (
        "PI-RADS v2.1 mô tả tối đa 4 tổn thương, kể cả tổn thương chính; kiểm tra lại."
    ),
}
