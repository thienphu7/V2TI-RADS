"""Unreviewed presentation fixtures; never a clinical scoring implementation."""

SCENARIOS = {
    "A": "A · Luồng bình thường",
    "B": "B · Thiếu dữ kiện",
    "C": "C · Provider lỗi",
    "D": "D · Kết quả đến muộn",
    "E": "E · Replay nghe liên tục",
}
LABEL = "Chế độ mô phỏng · Dữ liệu tổng hợp"
FIELD_LABELS = {
    "technique": "Kỹ thuật",
    "right_lobe": "Thùy phải",
    "left_lobe": "Thùy trái",
    "isthmus": "Eo tuyến",
    "lymph_nodes": "Hạch cổ",
    "conclusion": "Kết luận bản nháp",
    "location": "Vị trí",
    "size_mm": "Kích thước (mm)",
    "composition": "Thành phần",
    "echogenicity": "Độ hồi âm",
    "shape": "Hình dạng",
    "margin": "Bờ",
    "echogenic_foci": "Ổ tăng âm",
    "dictated_classification": "Chẩn đoán của bác sĩ",
}
NODULES: dict[str, dict[str, str | None]] = {
    "N1": {
        "location": "Thùy phải",
        "size_mm": "15",
        "composition": "Đặc",
        "echogenicity": "Giảm âm",
        "shape": "Rộng hơn cao",
        "margin": "Nhẵn",
        "echogenic_foci": "Không có ổ tăng âm",
        "dictated_classification": "TR4",
    },
    "N2": {
        "location": "Thùy trái",
        "size_mm": "8",
        "composition": "Hỗn hợp nang và đặc",
        "echogenicity": "Đồng âm",
        "shape": "Rộng hơn cao",
        "margin": "Nhẵn",
        "echogenic_foci": "Không có ổ tăng âm",
        "dictated_classification": None,
    },
}
EVIDENCE = {
    "N1": (
        "Nhân N1 thùy phải, 15 mm, đặc, giảm âm, rộng hơn cao, bờ nhẵn, "
        "không có ổ tăng âm. Bác sĩ đọc TR4."
    ),
    "N2": (
        "Nhân N2 thùy trái, 8 mm, hỗn hợp nang và đặc, đồng âm, rộng hơn cao, "
        "bờ nhẵn, không có ổ tăng âm."
    ),
}
MISSING_EVIDENCE = (
    "Nhân N2 thùy trái, 8 mm, hỗn hợp nang và đặc, đồng âm. Chưa mô tả hình dạng, bờ và ổ tăng âm."
)
ASSESSMENTS = {"N1": "4 điểm · TR4", "N2": "2 điểm · TR2"}
REPLAY: tuple[tuple[str, bool, str, dict[str, str]], ...] = (
    ("seg-001", False, "Nhân N1 kích thước…", {}),
    ("seg-001", True, "Nhân N1 kích thước 16 mm.", {"N1.size_mm": "16"}),
    ("seg-002", False, "Nhân N2 bờ…", {}),
    ("seg-002", True, "Nhân N2 bờ nhẵn.", {"N2.margin": "Nhẵn"}),
)


def fixture_values(scenario: str) -> dict[str, str | None]:
    """Return independent fixture values, preserving unmentioned sections."""
    values: dict[str, str | None] = {
        name: None for name in FIELD_LABELS if name not in NODULES["N1"]
    }
    for nodule_id, features in NODULES.items():
        for name, value in features.items():
            values[f"{nodule_id}.{name}"] = value
    if scenario == "B":
        for name in ("shape", "margin", "echogenic_foci"):
            values[f"N2.{name}"] = None
    return values


def fixture_transcript(scenario: str) -> str:
    """Return synthetic dictation, never derived from uploaded audio."""
    return EVIDENCE["N1"] + "\n" + (MISSING_EVIDENCE if scenario == "B" else EVIDENCE["N2"])
