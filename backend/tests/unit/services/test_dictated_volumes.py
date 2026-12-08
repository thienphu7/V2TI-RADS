"""Volumes are read as the physician dictates them; the app never computes one.

The ultrasound machine computes the volume and the physician reads it out. A report signed
before this change printed a volume the app computed from the sizes; it keeps printing it.
"""

from fastapi.testclient import TestClient

from app.schemas.reports import ReportCreate, ReportStatus, SegmentSource
from app.services.reports import ReportService


def description(service: ReportService, rid: str) -> str:
    sec = next(s for s in service.get(rid).report.sections if s.key == "description")
    return "\n".join("".join(sp.text for sp in line.spans) for line in sec.lines)


def new_case(service: ReportService, *lines: str) -> str:
    rid = service.create(ReportCreate(patient_id="p-demo-01", template_id="nodule")).id
    for line in lines:
        service.add_segment(rid, line, SegmentSource.TYPED)
    return rid


def test_a_signed_report_prints_only_the_dictated_volume(service) -> None:
    rid = new_case(
        service, "thùy phải kích thước 11 nhân 11 nhân 58", "thùy trái 15 nhân 14 nhân 45 4.9"
    )
    service.finalize(rid)
    text = description(service, rid)
    assert "11 x 11 x 58 mm." in text  # no volume dictated: none printed
    assert "15 x 14 x 45 mm ~ 4.9 ml" in text


def test_a_report_signed_before_keeps_its_computed_volume(service, store) -> None:
    rid = new_case(service, "thùy phải kích thước 11 nhân 11 nhân 58")
    service.finalize(rid)
    report = store.get_report(rid)
    report.state.volumes_dictated = False  # as stored before this change
    report.state.finalized_view = None  # kept views came later still
    store.save_report(report)
    assert service.get(rid).status is ReportStatus.FINALIZED
    assert "11 x 11 x 58 mm ~ 3.7 ml" in description(service, rid)
    # reopened, it is a draft again and follows the dictation
    service.reopen(rid)
    assert "11 x 11 x 58 mm." in description(service, rid)


def test_lymph_fields_name_their_side(client: TestClient) -> None:
    fields = client.get("/api/v1/field-definitions").json()["fields"]
    assert fields["lymph.right.status"]["label"] == "Hạch cổ phải"
    assert fields["lymph.left.status"]["label"] == "Hạch cổ trái"
    assert fields["lymph.right.description"]["label"] == "Mô tả hạch cổ phải"
    assert fields["lymph.left.description"]["label"] == "Mô tả hạch cổ trái"
    assert fields["gland.right_lobe_volume"]["kind"] == "number"
    assert fields["nodule.volume"]["label"] == "Thể tích"
