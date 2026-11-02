"""Physician-facing Vietnamese messages, keyed by issue code."""

MSG: dict[str, str] = {
    "MISSING_FEATURE": "Chưa mô tả đặc điểm: {feature}.",
    "SIZE_MISSING": "Chưa có kích thước nốt.",
    "TR_MISMATCH": "Mức TI-RADS bác sĩ đọc ({stated}) khác mức tính theo đặc điểm ({computed}).",
    "CYSTIC_NOT_ANECHOIC": "Nốt nang nhưng hồi âm không phải trống âm.",
}
