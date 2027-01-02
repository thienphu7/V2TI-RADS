"""O-RADS texts a physician reads; field labels and management come from the pack ontology."""

# the management of an exam whose lesions of the same category need different things
MANAGEMENT_OF_LESION = "Tổn thương {index}: {text}"

# what the codes of `ExamResult.notices` say (domain/orads/)
NOTICE_TEXTS: dict[str, str] = {
    "MENOPAUSE_FROM_AGE": (
        "Không rõ tình trạng mãn kinh: hệ thống dùng tuổi (trên 50 là đã mãn kinh, từ 55 là mãn "
        "kinh từ 5 năm)."
    ),
    "HEMORRHAGIC_LATE": (
        "Mãn kinh từ 5 năm: nang xuất huyết không còn được coi là điển hình; mô tả lại theo thành, "
        "vách và phần đặc để xếp mức."
    ),
    "MENOPAUSE_YEARS": (
        "Nang xuất huyết ở người đã mãn kinh: cần biết mãn kinh dưới hay từ 5 năm để xếp mức."
    ),
    "CORPUS_LUTEUM_AFTER_MENOPAUSE": (
        "Đã mãn kinh nhưng ghi nang hoàng thể; kiểm tra lại loại tổn thương để xếp mức."
    ),
    "MANAGEMENT_NEEDS_MENOPAUSE": (
        "Khuyến nghị theo dõi tùy tình trạng mãn kinh; chưa có nên không in khuyến nghị."
    ),
    "LESION_NOT_DESCRIBED": "Đã đọc là có tổn thương phần phụ nhưng chưa mô tả tổn thương nào.",
    "LESION_CONTRADICTED": (
        "Đã đọc là không có khối phần phụ nhưng có tổn thương được mô tả; kiểm tra lại."
    ),
    "OVARIES_NOT_SEEN": (
        "Không quan sát thấy hoặc đã cắt hai buồng trứng và không có tổn thương: không xếp mức "
        "O-RADS."
    ),
    "OVARY_ABNORMAL": (
        "Buồng trứng có bất thường khác mà không có tổn thương: bác sĩ quyết định mức O-RADS."
    ),
    "INADEQUATE_WITH_CATEGORY": (
        "Đã ghi không đánh giá được do kỹ thuật nhưng có tổn thương đủ dữ liệu xếp mức; không dùng "
        "mức 0."
    ),
    "NODULES_WITHOUT_LESION": (
        "Có nốt phúc mạc mà không có tổn thương phần phụ: O-RADS không có mức cho trường hợp này."
    ),
    "ASCITES_LOW_RISK": (
        "Có dịch ổ bụng cùng tổn thương mức 1-2: cần tìm nguyên nhân khác; hệ thống không tự nâng "
        "lên mức 5."
    ),
}
