"""Mock patients and demo cases (all names and identifiers are fictional).

Demo scenarios: correct recognition, misrecognition (real Zipformer output from the
benchmark recording SYN-003, split at the script's line breaks), missing information,
physician override, a finalized report ready to print, and an empty case for live dictation.
"""

from datetime import UTC, date, datetime, timedelta

from app.schemas.reports import (
    ConfirmationKind,
    Gender,
    Order,
    OverrideWrite,
    Patient,
    PatientHistory,
    ReportCreate,
    ReportUpdate,
    SegmentSource,
)
from app.services.interfaces import ReportStore
from app.services.reports import ReportService

PATIENTS = [
    Patient(id="p-demo-01", pid=24010501, full_name="Nguyễn Thị Lan", gender=Gender.FEMALE,
            date_of_birth=date(1979, 3, 14),
            history=PatientHistory(personal_thyroid_cancer=False, family_thyroid_cancer=False,
                                   radiation_exposure=False,
                                   thyroid_diseases=["Bướu nhân tuyến giáp"])),
    Patient(id="p-demo-02", pid=24010502, full_name="Trần Văn Minh", gender=Gender.MALE,
            date_of_birth=date(1965, 11, 2),
            history=PatientHistory(personal_thyroid_cancer=False, family_thyroid_cancer=False,
                                   radiation_exposure=False, thyroid_diseases=[])),
    Patient(id="p-demo-03", pid=24010503, full_name="Lê Thị Hoa", gender=Gender.FEMALE,
            date_of_birth=date(1988, 7, 21),
            history=PatientHistory(personal_thyroid_cancer=False, family_thyroid_cancer=True,
                                   radiation_exposure=False,
                                   thyroid_diseases=["Viêm giáp tự miễn"])),
    Patient(id="p-demo-04", pid=24010504, full_name="Phạm Quốc Bảo", gender=Gender.MALE,
            date_of_birth=date(1972, 1, 30), history=PatientHistory()),
    Patient(id="p-demo-05", pid=24010505, full_name="Hoàng Thị Mai", gender=Gender.FEMALE,
            date_of_birth=date(1993, 5, 9),
            history=PatientHistory(personal_thyroid_cancer=False, family_thyroid_cancer=False,
                                   radiation_exposure=False, thyroid_diseases=[])),
    Patient(id="p-demo-06", pid=24010506, full_name="Vũ Đức Anh", gender=Gender.MALE,
            date_of_birth=date(1958, 9, 17),
            history=PatientHistory(personal_thyroid_cancer=False, family_thyroid_cancer=False,
                                   radiation_exposure=False,
                                   thyroid_diseases=["Bướu nhân tuyến giáp"])),
]  # fmt: skip

CORRECT = [
    "thùy phải 11 17 59 5 chấm 8",
    "thùy trái 14 nhân 9 nhân 38 2.5",
    "thùy trái 1 phần 3 giữa có nhân đặc tăng âm",
    "bờ đều giới hạn rõ",
    "trục song song",
    "bên trong có vôi hóa thô",
    "KT 11 chấm 3 nhân 10 chấm 3 nhân 9 chấm 2 0 chấm 56 tirads 4",
    "hai bên không thấy hạch bệnh lý",
    "kết luận nhân tăng âm thùy trái T4",
]
# Zipformer-30M output for the reading of SYN-003 ("trục" -> "trụ", "vôi" -> "phôi" ...).
MISRECOGNIZED = [
    "thùy phải mười một mười bảy năm chín năm chấm tám",
    "thùy trái mười bốn nhân chín nhân ba tám hai chấm năm",
    "tùy trái một phần ba giữa có nhân đặc tăng âm",
    "bờ đều giới hạn rõ",
    "trụ song song",
    "bên trong có phôi hóa thô",
    "kt mười một chấm ba nhân mười chấm ba nhân chín chấm hai không chấm năm sáu thirat bốn",
    "kết luận nhân tăng âm thủy trái tim bốn",
]
MISSING_INFO = [
    "thùy phải kích thước 15 nhân 12 nhân 45",
    "thùy trái 16 x 13 x 48",
    "thùy phải 1/3 giữa có nhân giảm âm",
    "bờ không đều",
    "tirads 4",
]
OVERRIDE = [
    "thùy phải kích thước 22 nhân 18 nhân 47 9.7",
    "thùy trái kích thước 19 nhân 17 nhân 58 9 chấm 8",
    "thùy trái 1 phần 3 trên sát bao giáp phía trước có nhân đặc đồng âm",
    "bờ không đều giới hạn rõ",
    "trục lớn song song bề mặt da",
    "không có vi vôi hóa",
    "kích thước 10 chấm 2 9 phẩy 8 10 chấm 4 0 chấm 54 TIRADS 4",
    "hạch cổ phải nhóm VI có một hạch còn quan sát rõ rốn hạch",
    "KT 8 chấm 8 nhân 5 phẩy 5",
    "hạch cổ trái không thấy hạch bệnh lý",
    "kết luận nhân giảm âm thùy trái tirads 4",
    "hạch nhóm 6 bên phải nghĩ tới hạch viêm phản ứng",
]
# Earlier studies, so the history panel has something to show.
PRIOR_LAN = [
    "thùy phải kích thước 11 nhân 16 nhân 58",
    "thùy trái 14 nhân 9 nhân 37",
    "thùy trái 1/3 giữa có nhân đặc tăng âm bờ đều giới hạn rõ trục song song",
    "bên trong có vôi hóa thô kích thước 9 chấm 1 nhân 8 nhân 7 chấm 5 tirads 4",
    "hai bên không thấy hạch bệnh lý",
]
PRIOR_HOA = [
    "thùy phải kích thước 21 nhân 17 nhân 46",
    "thùy trái kích thước 18 nhân 16 nhân 55",
    "nhu mô giảm âm không đồng nhất",
    "hai bên không thấy hạch bệnh lý",
    "kết luận nhu mô giảm âm không đồng nhất",
]
NORMAL = [
    "thùy phải kích thước 17 nhân 14 nhân 56 7",
    "thùy trái kích thước 16 x 12 x 55 5 chấm 5",
    "nhu mô đồng nhất tưới máu bình thường",
    "không thấy hạch cổ hai bên",
    "kết luận tuyến giáp bình thường",
]


def _order(base: datetime, n: int, diagnosis: str) -> Order:
    return Order(
        ordered_at=base - timedelta(minutes=40 - n * 5),
        exam_type="Ngoại trú",
        service="Siêu âm",
        order_name="Siêu âm tuyến giáp và hạch vùng cổ",
        rpid=f"RP{2401050 + n:08d}",
        clinical_diagnosis=diagnosis,
    )


def seed_demo(store: ReportStore, service: ReportService) -> None:
    """Create mock patients and demo cases when the database is empty."""
    if store.count_reports() > 0:
        return
    for p in PATIENTS:
        store.save_patient(p)
    base = datetime.now(UTC).replace(second=0, microsecond=0)

    def dictate(
        report_id: str, lines: list[str], source: SegmentSource, engine: str | None = None
    ) -> None:
        for i, line in enumerate(lines):
            at = base + timedelta(seconds=6 * i)
            service.add_segment(
                report_id,
                line,
                source,
                engine=engine,
                started_at=at,
                ended_at=at + timedelta(seconds=4),
            )

    signers = ReportUpdate(doctor_name="BS. Demo Chẩn Đoán", typist_name="Thư ký Demo")

    def prior(patient_id: str, lines: list[str], days_ago: int, diagnosis: str) -> None:
        r = service.create(ReportCreate(patient_id=patient_id, template_id="nodule",
                                        order=_order(base, 0, diagnosis)))  # fmt: skip
        service.update(r.id, signers)
        dictate(r.id, lines, SegmentSource.SEED)
        service.confirm(r.id, ConfirmationKind.DEFAULTS)
        service.finalize(r.id)
        service.mark_printed(r.id)
        stored = store.get_report(r.id)
        assert stored is not None
        shift = timedelta(days=days_ago)
        for seg in stored.state.transcript:
            seg.started_at -= shift
        stored.order.ordered_at -= shift
        stored.created_at -= shift
        stored.updated_at -= shift
        stored.finalized_at = stored.updated_at
        stored.printed_at = stored.updated_at
        store.save_report(stored)

    prior("p-demo-01", PRIOR_LAN, 182, "Bướu nhân tuyến giáp")
    prior("p-demo-03", PRIOR_HOA, 365, "Viêm giáp tự miễn")

    # 1. correct recognition
    r = service.create(
        ReportCreate(
            patient_id="p-demo-01",
            template_id="nodule",
            order=_order(base, 1, "Theo dõi bướu nhân tuyến giáp"),
        )
    )
    service.update(r.id, signers)
    dictate(r.id, CORRECT, SegmentSource.SEED)

    # 2. misrecognition: real ASR output, fields missed by the extractor are left to the doctor
    r = service.create(
        ReportCreate(
            patient_id="p-demo-02",
            template_id="nodule",
            order=_order(base, 2, "Khám sức khỏe, sờ thấy nhân giáp"),
        )
    )
    service.update(r.id, signers)
    dictate(r.id, MISRECOGNIZED, SegmentSource.ASR, engine="zipformer-30m-rnnt")

    # 3. missing information
    r = service.create(
        ReportCreate(
            patient_id="p-demo-04",
            template_id="nodule",
            order=_order(base, 3, "Nhân giáp thùy phải"),
        )
    )
    dictate(r.id, MISSING_INFO, SegmentSource.SEED)

    # 4. physician override: dictation said "đồng âm", the doctor chose "giảm âm"
    r = service.create(
        ReportCreate(
            patient_id="p-demo-03",
            template_id="nodule",
            order=_order(base, 4, "Viêm giáp tự miễn, theo dõi nhân giáp"),
        )
    )
    service.update(r.id, signers)
    dictate(r.id, OVERRIDE, SegmentSource.SEED)
    nid = service.get(r.id).nodules[0].id
    service.set_override(r.id, f"nodules.{nid}.echogenicity", OverrideWrite(value="hypoechoic"))

    # 5. finalized report, ready for preview and print
    r = service.create(
        ReportCreate(
            patient_id="p-demo-05",
            template_id="normal",
            order=_order(base, 5, "Khám sức khỏe định kỳ"),
        )
    )
    service.update(r.id, signers)
    dictate(r.id, NORMAL, SegmentSource.SEED)
    service.confirm(r.id, ConfirmationKind.DEFAULTS)
    service.finalize(r.id)

    # 6. empty case for live dictation
    r = service.create(
        ReportCreate(
            patient_id="p-demo-06",
            template_id="nodule",
            order=_order(base, 6, "Theo dõi nhân giáp"),
        )
    )
    service.update(r.id, signers)
