"""Fictional patient registry and two earlier studies (all names and identifiers are fictional).

The registry stands in for the hospital system until the app is connected to it (ADR 0008): the
physician types one of these PIDs in the new-case dialog. Nguyễn Thị Lan and Lê Thị Hoa also
have an earlier, printed study, so the history panel has something to show. New cases are
created through the dialog; no open case is seeded.
"""

from datetime import UTC, date, datetime, timedelta

from app.schemas.reports import (
    ConfirmationKind,
    Gender,
    Order,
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

# The rest of the registry: PIDs a tester can type in the new-case dialog (ADR 0008).
REGISTRY = [
    *PATIENTS,
    *(
        Patient(id=f"p-demo-{n:02d}", pid=24010500 + n, full_name=name, gender=gender,
                date_of_birth=born)
        for n, name, gender, born in [
            (7, "Đặng Thị Thu", Gender.FEMALE, date(1984, 2, 11)),
            (8, "Bùi Văn Hùng", Gender.MALE, date(1969, 6, 3)),
            (9, "Đỗ Thị Ngọc", Gender.FEMALE, date(1990, 12, 25)),
            (10, "Ngô Minh Tuấn", Gender.MALE, date(1977, 8, 19)),
            (11, "Dương Thị Hạnh", Gender.FEMALE, date(1961, 4, 7)),
            (12, "Lý Quang Huy", Gender.MALE, date(1995, 10, 30)),
            (13, "Trịnh Thị Yến", Gender.FEMALE, date(1982, 3, 16)),
            (14, "Mai Văn Long", Gender.MALE, date(1955, 7, 22)),
            (15, "Phan Thị Thảo", Gender.FEMALE, date(1999, 1, 5)),
            (16, "Hồ Đức Thắng", Gender.MALE, date(1973, 11, 9)),
            (17, "Võ Thị Kim", Gender.FEMALE, date(1966, 5, 28)),
            (18, "Tạ Văn Sơn", Gender.MALE, date(1987, 9, 13)),
            (19, "Lương Thị Nga", Gender.FEMALE, date(1975, 2, 2)),
            (20, "Cao Minh Khoa", Gender.MALE, date(2001, 6, 17)),
        ]
    ),
]  # fmt: skip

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
    """Add registry patients that are missing; seed the earlier studies into an empty database."""
    known_pids = {p.pid for p in store.list_patients()}
    for patient in REGISTRY:
        if patient.pid not in known_pids and store.get_patient(patient.id) is None:
            store.save_patient(patient)
    if store.count_reports() > 0:
        return
    base = datetime.now(UTC).replace(second=0, microsecond=0)
    signers = ReportUpdate(doctor_name="BS. Demo Chẩn Đoán", typist_name="Thư ký Demo")

    def prior(patient_id: str, lines: list[str], days_ago: int, diagnosis: str) -> None:
        r = service.create(ReportCreate(patient_id=patient_id, template_id="nodule",
                                        order=_order(base, 0, diagnosis)))  # fmt: skip
        service.update(r.id, signers)
        for i, line in enumerate(lines):
            at = base + timedelta(seconds=6 * i)
            service.add_segment(
                r.id, line, SegmentSource.SEED, started_at=at, ended_at=at + timedelta(seconds=4)
            )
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
