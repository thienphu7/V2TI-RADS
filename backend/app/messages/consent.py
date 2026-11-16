"""Consent notice for processing a physician's voice recordings (ADR 0009).

Written against the Personal Data Protection Law 91/2025/QH15 (Article 9) and Decree
356/2025/ND-CP (Articles 4 and 6), which replaced Decree 13/2023/ND-CP on 2026-01-01. The text is
a DRAFT until the hospital's legal department approves it: change VOICE_NOTICE_VERSION with every
edit. A new version (or controller name) changes the notice hash, and every user is asked again.
"""

import hashlib
import json

from app.schemas.auth import ConsentNotice

VOICE_NOTICE_VERSION = "2026-11-16-draft1"

DEFAULT_CONTROLLER = "Hệ thống Y tế Vinmec"

PURPOSE_VOICE_PROFILE = "voice_profile"
PURPOSE_MODEL_TRAINING = "voice_model_training"


def build_voice_notice(controller: str) -> ConsentNotice:
    """The current notice, with the hash of exactly what the physician is shown."""
    controller = controller.strip() or DEFAULT_CONTROLLER
    content = {
        "version": VOICE_NOTICE_VERSION,
        "title": "Đồng ý xử lý dữ liệu giọng nói",
        "intro": (
            "Voice2TI-RADS có thể điều chỉnh nhận dạng giọng nói theo giọng đọc của từng bác sĩ. "
            "Để làm việc đó, hệ thống cần lưu và xử lý bản ghi giọng nói của anh/chị. "
            "Anh/chị quyết định riêng cho từng mục đích dưới đây."
        ),
        "sensitive_notice": (
            "Bản ghi giọng nói dùng để thích nghi theo giọng của một người có thể là dữ liệu "
            "sinh trắc học, tức dữ liệu cá nhân nhạy cảm theo điểm đ khoản 1 Điều 4 "
            "Nghị định 356/2025/NĐ-CP. Hệ thống chỉ xử lý dữ liệu này khi anh/chị đồng ý."
        ),
        "sections": [
            {
                "heading": "Dữ liệu được xử lý",
                "body": (
                    "Bản ghi âm giọng đọc của anh/chị (đoạn đọc mẫu và lời đọc kết quả siêu âm), "
                    "văn bản máy nhận dạng, văn bản anh/chị đã sửa, cùng các tham số hiệu chỉnh "
                    "và từ vựng rút ra từ đó. Các dữ liệu này gắn với tài khoản của anh/chị."
                ),
            },
            {
                "heading": "Bên kiểm soát và xử lý dữ liệu",
                "body": (
                    f"{controller}. Dữ liệu được lưu trên máy chủ của bệnh viện, không chuyển "
                    "ra ngoài bệnh viện và không cung cấp cho bên thứ ba."
                ),
            },
            {
                "heading": "Thời gian lưu",
                "body": (
                    "Cho đến khi anh/chị rút lại sự đồng ý, yêu cầu xóa, hoặc tài khoản bị đóng."
                ),
            },
            {
                "heading": "Quyền của anh/chị",
                "body": (
                    "Anh/chị có quyền được biết, xem, chỉnh sửa, yêu cầu cung cấp, hạn chế, "
                    "phản đối việc xử lý và yêu cầu xóa dữ liệu của mình; có quyền rút lại sự "
                    "đồng ý bất kỳ lúc nào tại mục Quyền riêng tư của tài khoản; có quyền khiếu "
                    "nại theo quy định của pháp luật. Việc rút lại không ảnh hưởng đến việc xử lý "
                    "đã thực hiện trước đó. Bệnh viện phản hồi và thực hiện yêu cầu trong thời "
                    "hạn pháp luật quy định."
                ),
            },
            {
                "heading": "Nghĩa vụ của anh/chị",
                "body": (
                    "Chỉ ghi giọng nói của chính mình trong tài khoản của mình và không dùng "
                    "chung tài khoản với người khác."
                ),
            },
            {
                "heading": "Nếu anh/chị không đồng ý",
                "body": (
                    "Anh/chị vẫn dùng đầy đủ Voice2TI-RADS. Hệ thống nhận dạng với thiết lập "
                    "chung của khoa và không lưu giọng nói của anh/chị cho các mục đích này."
                ),
            },
        ],
        "purposes": [
            {
                "id": PURPOSE_VOICE_PROFILE,
                "title": "Hồ sơ giọng cá nhân",
                "description": (
                    "Lưu đoạn đọc mẫu và lời đọc của tôi để hiệu chỉnh micro, tham số nhận dạng "
                    "và từ vựng riêng cho tài khoản của tôi."
                ),
            },
            {
                "id": PURPOSE_MODEL_TRAINING,
                "title": "Cải thiện mô hình dùng chung của khoa",
                "description": (
                    "Dùng bản ghi giọng đọc và văn bản tôi đã sửa để huấn luyện và đánh giá "
                    "mô hình nhận dạng giọng nói dùng chung trong khoa."
                ),
            },
        ],
    }
    canonical = json.dumps(content, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return ConsentNotice.model_validate(
        {**content, "sha256": hashlib.sha256(canonical.encode("utf-8")).hexdigest()}
    )
