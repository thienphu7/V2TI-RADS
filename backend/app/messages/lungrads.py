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
        "Bệnh nhân đã chẩn đoán ung thư phổi: không phân loại Lung-RADS (ACR note {note})."
    ),
    "LUNGRADS_NEGATED_QUOTE": (
        "{where}AI ghi “{feature}” nhưng câu trích là lời phủ định (“{quote}”); đã để trống giá "
        "trị này, hãy kiểm tra và điền nếu cần."
    ),
    "LUNGRADS_SUGGEST_0": (
        "Có tổn thương nghĩ tới viêm nhiễm: có thể xếp Lung-RADS 0 (CLVT liều thấp sau 1-3 "
        "tháng); bác sĩ quyết định."
    ),
    # shown under the code LUNGRADS_SUGGEST_0 when a consolidation suggests it (v2026)
    "LUNGRADS_SUGGEST_0_CONSOLIDATION": (
        "Có đông đặc phân thùy hoặc thùy phổi: có thể xếp Lung-RADS 0 (CLVT liều thấp sau 1-3 "
        "tháng); bác sĩ quyết định."
    ),
    "LUNGRADS_JUXTAPLEURAL_UNCONFIRMED": (
        "{nodule}: nốt cạnh màng phổi chưa ghi rõ có tiếp xúc màng phổi và không co kéo; đang xếp "
        "theo kích thước, đủ hai điều này thì xếp mức 1."
    ),
    "LUNGRADS_CYST_COMPONENT_SEPARATE": (
        "Nang thành mỏng hoặc thành dày có nốt kèm theo: mô tả nốt đó thành một nốt riêng để phân "
        "loại."
    ),
    "LUNGRADS_ZERO_NOT_REPEATED": (
        "Có dấu hiệu viêm nhiễm nhưng lần trước đã xếp Lung-RADS 0: không xếp 0 hai lần liên tiếp, "
        "phân loại theo tổn thương hiện tại."
    ),
    "LUNGRADS_CHRONIC_NODULAR_DISEASE": (
        "Nghi bệnh dạng nốt mạn tính: có thể xếp Lung-RADS 2 và chuyển khám chuyên khoa; bác sĩ "
        "quyết định."
    ),
    "LUNGRADS_SUGGEST_S": (
        "Có phát hiện có thể có ý nghĩa ngoài ung thư phổi ({features}): cân nhắc thêm S; bác sĩ "
        "quyết định. Tiêu chí gợi ý S chờ bác sĩ duyệt."
    ),
    "LUNGRADS_GROWTH_NOT_DICTATED": (
        "{nodule}: {part} đo tăng {delta} {unit} ({prior} → {current} {unit}) sau {days} ngày, "
        "vượt ngưỡng tăng kích thước, nhưng diễn biến ghi “{said}”; mức chưa tính là tăng, bác "
        "sĩ kiểm tra lại."
    ),
    "LUNGRADS_GROWTH_INTERVAL_OVER_12_MONTHS": (
        "{nodule}: {part} đo tăng {delta} {unit} ({prior} → {current} {unit}), vượt ngưỡng tăng "
        "kích thước, nhưng hai lần chụp cách nhau {days} ngày (hơn 12 tháng); bác sĩ xác nhận "
        "diễn biến: tăng, tăng chậm hay ổn định."
    ),
    "LUNGRADS_GROWTH_INTERVAL_UNKNOWN": (
        "{nodule}: {part} đo tăng {delta} {unit} ({prior} → {current} {unit}), vượt ngưỡng tăng "
        "kích thước, nhưng chưa rõ khoảng cách giữa hai lần chụp; bác sĩ ghi ngày phim đối chiếu "
        "và xác nhận diễn biến."
    ),
    "LUNGRADS_GROWTH_BELOW_THRESHOLD": (
        "{nodule}: {part} ghi “{said}” nhưng số đo thay đổi {delta} {unit} ({prior} → {current} "
        "{unit}), chưa vượt ngưỡng tăng kích thước; bác sĩ kiểm tra lại."
    ),
    "LUNGRADS_STEP_INTERVAL_UNKNOWN": (
        "{nodule}: hạ bậc từ mức {prior} lần trước, nhưng chưa rõ khoảng cách giữa hai lần chụp "
        "(mức 3 cần tái khám 6 tháng, 4A cần 3 tháng); bác sĩ kiểm tra lại."
    ),
    "LUNGRADS_STEP_OTHER_INTERVAL": (
        "{nodule}: lần trước mức {prior}, nhưng lần chụp này không phải tái khám đúng hẹn (mức 3: "
        "6 tháng, 4A: 3 tháng); ACR không ghi mức cho trường hợp này, bác sĩ kiểm tra lại."
    ),
    # the two reminders above after a category 4B, which steps down only in v2026
    "LUNGRADS_STEP_INTERVAL_UNKNOWN_4B": (
        "{nodule}: giữ mức {prior} lần trước vì chưa rõ khoảng cách giữa hai lần chụp "
        "(chỉ xét hạ mức nếu đây là CT 3 tháng thay cho đánh giá chẩn đoán)."
    ),
    "LUNGRADS_STEP_OTHER_INTERVAL_4B": (
        "{nodule}: giữ mức {prior} lần trước vì chưa xác nhận đây là CT 3 tháng "
        "thay cho đánh giá chẩn đoán."
    ),
    "LUNGRADS_COMPARISON_DATE": (
        "Ngày phim đối chiếu “{date}” không đọc được hoặc sau ngày chụp này nên chưa tính được "
        "khoảng cách giữa hai lần chụp; ghi lại dạng ngày/tháng/năm."
    ),
    "LUNGRADS_AWAITING_REVIEW": (
        "Mức Lung-RADS {category} dựa trên quy tắc chờ bác sĩ duyệt ({features})."
    ),
    "LUNGRADS_SUGGEST_4X": (
        "{nodule}: mức {category} kèm đặc điểm tăng nghi ngờ; có thể nâng lên 4X, bác sĩ xác nhận."
    ),
}

# Short texts of the codes in the Lung-RADS result (``LungRadsView``), served next to the field
# definitions for the exam bar; the reminders above give the numbers. One per member of
# ``Notice`` and ``ZeroReason`` (tests/unit/services/test_lungrads_texts.py).
NOTICE_TEXTS: dict[str, str] = {
    "MEAN_FROM_SINGLE_AXIS": "Có nốt chỉ đo một trục; đường kính trung bình lấy theo trục đó.",
    "GROWTH_NOT_DICTATED": "Số đo cho thấy nốt tăng kích thước nhưng diễn biến không ghi là tăng.",
    "GROWTH_BELOW_THRESHOLD": "Diễn biến ghi tăng nhưng số đo chưa vượt ngưỡng tăng kích thước.",
    "GROWTH_INTERVAL_OVER_12_MONTHS": (
        "Nốt tăng quá ngưỡng nhưng hai lần chụp cách nhau hơn 12 tháng; bác sĩ xác nhận diễn biến."
    ),
    "GROWTH_INTERVAL_UNKNOWN": ("Nốt tăng quá ngưỡng nhưng chưa rõ khoảng cách giữa hai lần chụp."),
    "PRIOR_CATEGORY_UNKNOWN": "Có nốt ổn định hoặc nhỏ đi mà chưa rõ mức Lung-RADS lần trước.",
    "CONSIDER_4X_GGN_GROWTH": (
        "Nốt kính mờ tăng kích thước: cân nhắc 4X nếu tăng gấp đôi trong 1 năm."
    ),
    "SOLID_COMPONENT_NOT_MEASURED": "Nốt bán đặc chưa đo phần đặc; mức đang tính là mức thấp nhất.",
    "EVOLUTION_NOT_APPLICABLE": "Diễn biến phần đặc chỉ dùng cho nốt bán đặc.",
    "CATEGORY_MISMATCH": "Mức Lung-RADS bác sĩ đọc khác mức tính theo dữ liệu.",
    "NODULE_COUNT_MISMATCH": "Số lượng nốt đã đọc không khớp với số nốt được mô tả.",
    "NODULES_NOT_DESCRIBED": "Đã đọc là có nốt nhưng chưa mô tả nốt nào.",
    "STEP_INTERVAL_UNKNOWN": (
        "Hạ bậc theo mức lần trước nhưng chưa rõ khoảng cách giữa hai lần chụp."
    ),
    "STEP_OTHER_INTERVAL": "Lần chụp này không phải tái khám đúng hẹn của mức 3 hoặc 4A.",
    # v2026
    "JUXTAPLEURAL_UNCONFIRMED": (
        "Nốt cạnh màng phổi chưa ghi rõ tiếp xúc màng phổi và không co kéo; đang xếp theo "
        "kích thước."
    ),
    "CYST_COMPONENT_SEPARATE": "Nốt kèm theo nang cần mô tả thành một nốt riêng.",
    "ZERO_NOT_REPEATED": "Lần trước đã xếp Lung-RADS 0; không xếp 0 hai lần liên tiếp.",
    "CHRONIC_NODULAR_DISEASE": "Nghi bệnh dạng nốt mạn tính: có thể xếp Lung-RADS 2.",
}
# Texts that differ in one version, by its rules version.
NOTICE_TEXTS_OF: dict[str, dict[str, str]] = {
    "ACR-LungRADS-v2026": {
        "STEP_OTHER_INTERVAL": (
            "Lần chụp này chưa đủ điều kiện hạ mức theo lịch và loại tái khám."
        ),
    },
}
ZERO_REASON_TEXTS: dict[str, str] = {
    "comparison_pending": "đang chờ phim chụp cũ để so sánh",
    "not_fully_evaluable": "không đánh giá được toàn bộ phổi",
    "infection": "tổn thương nghĩ tới viêm nhiễm",
    "consolidation": "đông đặc phân thùy hoặc thùy phổi",
}

# what grew, in the growth reminders
GROWN_PART: dict[str, str] = {"nodule": "đường kính / thể tích", "solid_component": "phần đặc"}

# The Lung-RADS findings column (domain/lungrads/layout.py); field labels come from the pack
# ontology (data/forms/lungrads-*/ontology.yaml).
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
