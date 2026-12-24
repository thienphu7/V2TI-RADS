"""Golden snapshot of the Lung-RADS pipeline on synthetic cases, with no model call.

Safety net for the per-system restructuring: the LLM request, the category, the reminders and
the printed report of every case below must stay identical.
``tests/unit/golden/test_lungrads_golden.py`` rebuilds the snapshot and compares it with
``tests/fixtures/golden/lungrads_golden.jsonl``.

Each case is a dictation written for this file (no patient) and the LLM answer it stands for,
stored through ``ReportService.store_slm_result`` as the SLM runner does. The expected results
record what the app does today; they are not a clinical reference.

Usage (repository root, project venv):
  .venv/Scripts/python.exe backend/tests/golden/make_lungrads_golden.py          # compare
  .venv/Scripts/python.exe backend/tests/golden/make_lungrads_golden.py --write  # rewrite
"""

import argparse
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "backend") not in sys.path:  # run as a script, outside pytest
    sys.path.insert(0, str(REPO_ROOT / "backend"))

from app.adapters.storage import migrations  # noqa: E402
from app.adapters.storage.sql import SqlStore  # noqa: E402
from app.core.errors import FinalizationBlockedError  # noqa: E402
from app.forms import load_form_packs  # noqa: E402
from app.schemas.lungrads import LungExtraction  # noqa: E402
from app.schemas.reports import (  # noqa: E402
    ConfirmationKind,
    OverrideWrite,
    ReportCreate,
    ReportRead,
    SegmentSource,
    SlmRecord,
)
from app.services.reports import (  # noqa: E402
    ReportService,
    load_builtin_templates,
    load_rules,
)
from app.services.seed import PATIENTS  # noqa: E402
from app.services.slm import slm_input, transcript_hash  # noqa: E402
from tests.golden import make_tirads_golden as tirads  # noqa: E402

FIXTURE_PATH = REPO_ROOT / "backend" / "tests" / "fixtures" / "golden" / "lungrads_golden.jsonl"
FORM_ID = "lungrads-2022"
FORMS = ["tirads-acr-2017", FORM_ID]
FORMAT = "lungrads-golden/1"

Values = dict[str, Any]


@dataclass(frozen=True)
class Case:
    """``exam`` and ``nodules`` map a dictated line to the values the LLM reads in it."""

    id: str
    exam: dict[str, Values] = field(default_factory=dict)
    nodules: tuple[tuple[str, Values], ...] = ()
    template: str = "lungrads-nodule"

    @property
    def lines(self) -> list[str]:
        return [*self.exam, *(line for line, _ in self.nodules)]

    @property
    def answer(self) -> dict[str, Any]:
        def read(line: str, values: Values) -> dict[str, Any]:
            return {k: {"value": v, "quote": line} for k, v in values.items()}

        exam: dict[str, Any] = {}
        for line, values in self.exam.items():
            exam.update(read(line, values))
        nodules = [{"quote": line, "fields": read(line, v)} for line, v in self.nodules]
        return {"schema_version": "0.1", "fields": exam, "nodules": nodules}


BASELINE: dict[str, Values] = {"không có phim cũ để so sánh": {"exam.comparison": "none"}}
FOLLOW_UP: dict[str, Values] = {
    "so sánh với phim ngày 10 tháng 6 năm 2025": {
        "exam.comparison": "available",
        "exam.comparison_date": "10/6/2025",
    }
}
SINGLE: dict[str, Values] = {"có một nốt phổi": {"lungs.nodule_count": "single"}}
NO_NODULE: dict[str, Values] = {"không thấy nốt phổi": {"lungs.nodule_count": "none"}}


def _dims(long_mm: float, short_mm: float) -> dict[str, float]:
    return {"long_mm": long_mm, "short_mm": short_mm}


CASES = (
    Case("normal", {**BASELINE, **NO_NODULE}, template="lungrads-normal"),
    Case(
        "normal-dictated",
        {
            **BASELINE,
            **NO_NODULE,
            "DLP 97, chất lượng hình ảnh tốt": {
                "exam.dlp_mgy_cm": 97,
                "exam.image_quality": "good",
            },
            "màng phổi bình thường, không có hạch trung thất": {
                "pleura.status": "normal",
                "lymph.mediastinal_hilar": "absent",
            },
            "động mạch chủ lên 32 mm, thân chung động mạch phổi 24 mm": {
                "aorta.ascending_diameter_mm": 32,
                "pulmonary_artery.diameter_mm": 24,
            },
            "không vôi hóa động mạch vành": {"coronary.calcification": "none"},
        },
        template="lungrads-normal",
    ),
    Case(
        "solid-8mm-switches-template",
        {**BASELINE, **SINGLE},
        (
            (
                "nốt đặc thùy trên phổi phải bờ đều 9 x 7 mm",
                {
                    "attenuation": "solid",
                    "lobe": "right_upper",
                    "margin": "smooth",
                    "size": _dims(9, 7),
                    "evolution": "baseline",
                },
            ),
        ),
        template="lungrads-normal",
    ),
    Case(
        "solid-4mm",
        {**BASELINE, **SINGLE},
        (
            (
                "nốt đặc thùy giữa 4 x 4 mm, lát 120 chuỗi 3",
                {
                    "attenuation": "solid",
                    "lobe": "right_middle",
                    "size": _dims(4, 4),
                    "evolution": "baseline",
                    "series": 3,
                    "image": 120,
                },
            ),
        ),
    ),
    Case(
        "solid-new-spiculated",
        {**FOLLOW_UP, **SINGLE},
        (
            (
                "nốt đặc mới xuất hiện thùy trên phổi trái bờ tua gai 16 x 14 mm xâm lấn màng phổi",
                {
                    "attenuation": "solid",
                    "lobe": "left_upper",
                    "margin": "spiculated",
                    "size": _dims(16, 14),
                    "evolution": "new",
                    "suspicious_features": ["pleural_invasion"],
                },
            ),
        ),
    ),
    Case(
        "part-solid",
        {**BASELINE, **SINGLE},
        (
            (
                "nốt bán đặc thùy dưới phổi phải 12 x 10 mm phần đặc 6 mm",
                {
                    "attenuation": "part_solid",
                    "lobe": "right_lower",
                    "size": _dims(12, 10),
                    "solid_component_mm": 6,
                    "evolution": "baseline",
                },
            ),
        ),
    ),
    Case(
        "ground-glass-and-growing",
        {**FOLLOW_UP, "có vài nốt phổi": {"lungs.nodule_count": "multiple_lt10"}},
        (
            (
                "nốt kính mờ thùy lưỡi 20 x 18 mm không đổi",
                {
                    "attenuation": "ground_glass",
                    "lobe": "lingula",
                    "size": _dims(20, 18),
                    "evolution": "stable",
                },
            ),
            (
                "nốt đặc thùy dưới phổi trái 9 x 9 mm tăng kích thước, trước đây 6 x 6 mm",
                {
                    "attenuation": "solid",
                    "lobe": "left_lower",
                    "size": _dims(9, 9),
                    "prior_size": _dims(6, 6),
                    "evolution": "growing",
                },
            ),
        ),
    ),
    Case(
        "benign-calcified",
        {**BASELINE, **SINGLE},
        (
            (
                "nốt đặc thùy dưới phổi phải 7 x 7 mm vôi hóa lành tính dạng trung tâm",
                {
                    "attenuation": "solid",
                    "lobe": "right_lower",
                    "size": _dims(7, 7),
                    "calcification": "benign",
                    "calcification_pattern": ["central"],
                    "evolution": "baseline",
                },
            ),
        ),
    ),
    Case(
        "known-cancer",
        {
            "ung thư phổi trái đã điều trị": {
                "exam.clinical_diagnosis": "Ung thư phổi trái đã điều trị",
                "exam.known_lung_cancer": True,
            },
            **FOLLOW_UP,
            **SINGLE,
        },
        (
            (
                "khối đặc thùy trên phổi trái 36 x 29 mm",
                {"attenuation": "solid", "lobe": "left_upper", "size": _dims(36, 29)},
            ),
        ),
    ),
    Case(
        "airway-nodule",
        {
            **BASELINE,
            **NO_NODULE,
            "nốt trong lòng phế quản phân thùy": {"airway.nodule": "segmental_or_proximal"},
        },
    ),
    Case(
        "cyst",
        {
            **BASELINE,
            **NO_NODULE,
            "nang khí thành dày thùy trên phổi phải": {
                "cyst.type": "thick_walled",
                "cyst.lobe": "right_upper",
                "cyst.change": "baseline",
            },
        },
    ),
    Case(
        "infection",
        {
            **BASELINE,
            **NO_NODULE,
            "tổn thương nghi viêm phổi": {
                "lungs.other_findings": ["infection"],
                "lungs.other_description": "Đông đặc nghi viêm phổi thùy dưới phổi phải",
            },
        },
    ),
    Case(
        "incidental",
        {
            **BASELINE,
            **NO_NODULE,
            "vôi hóa động mạch vành nặng": {"coronary.calcification": "severe"},
            "động mạch chủ lên 45 mm": {
                "aorta.ascending_diameter_mm": 45,
                "aorta.status": "enlarged",
            },
            "khối tuyến thượng thận": {"adrenal.status": "mass"},
            "tràn dịch màng phổi trái": {
                "pleura.status": "abnormal",
                "pleura.findings": ["effusion"],
                "pleura.description": "Ít dịch khoang màng phổi trái",
            },
            "thoái hóa cột sống": {"bones.status": "degenerative"},
        },
    ),
    Case(
        "incomplete-nodule",
        {"đang chờ phim cũ": {"exam.comparison": "pending"}, **SINGLE},
        (("nốt đặc thùy trên phổi phải", {"attenuation": "solid", "lobe": "right_upper"}),),
    ),
    Case(
        "unknown-keys-and-values",
        {
            **BASELINE,
            **SINGLE,
            "câu đọc có giá trị lạ": {"heart.status": "strange", "thyroid.status": "normal"},
        },
        (("nốt 5 x 5 mm", {"attenuation": "liquid", "size": _dims(5, 5), "composition": "x"}),),
    ),
    Case("nothing-read", {"một hai ba bốn": {}}),
    # every kind of reminder at once; also read by the test of the exam bar (ui/src/rads/lungrads)
    Case(
        "follow-up-with-reminders",
        {
            "so sánh với phim ngày hai mươi tháng năm năm hai nghìn không trăm hai mươi tư": {
                "exam.comparison": "available",
                "exam.comparison_date": "hai mươi tháng năm năm hai nghìn không trăm hai mươi tư",
            },
            "có vài nốt phổi": {"lungs.nodule_count": "multiple_lt10"},
            "đông đặc nghi viêm": {"lungs.other_findings": ["infection"]},
            "vôi hóa động mạch vành nặng": {"coronary.calcification": "severe"},
            "có khối tuyến vú phải": {"breast.status": "mass"},
        },
        (
            (
                "nốt đặc thùy trên phổi phải 8,8 mm, trước 6 mm, ổn định, lần trước mức 3",
                {
                    "attenuation": "solid",
                    "lobe": "right_upper",
                    "mean_diameter_mm": 8.8,
                    "prior_size": {"long_mm": 6},
                    "evolution": "stable",
                    "prior_category": "3",
                },
            ),
            (
                "nốt đặc thùy dưới phổi trái 16 mm ổn định",
                {
                    "attenuation": "solid",
                    "lobe": "left_lower",
                    "size": {"long_mm": 16},
                    "evolution": "stable",
                },
            ),
            ("nốt bán đặc thùy lưỡi", {"attenuation": "part_solid", "lobe": "lingula"}),
        ),
    ),
)


def new_service() -> tuple[ReportService, SqlStore]:
    """Both forms on a fresh in-memory database, on a fixed clock."""
    store = SqlStore.from_url("sqlite://")
    migrations.upgrade(store.engine)
    for patient in PATIENTS:
        store.save_patient(patient)
    service = ReportService(
        store,
        load_rules(tirads.DEPARTMENT_RULES),
        load_builtin_templates(str(tirads.TEMPLATES_DIR)),
        clock=lambda: tirads.FIXED_TIME,
        slm_sole_source=tirads.SLM_SOLE_SOURCE,
        forms=load_form_packs(str(REPO_ROOT / "data" / "forms"), FORMS),
        allow_draft_forms=True,
    )
    return service, store


def app_request(service: ReportService) -> Any:
    """The Lung-RADS request as ``app.main.build_slm`` builds it."""
    system = service.systems.get(FORM_ID)
    assert system is not None
    return system.reader().request


def shared_snapshot(service: ReportService) -> dict[str, Any]:
    """The LLM request, which does not depend on a case."""
    request = app_request(service)
    return {
        "kind": "shared",
        "format": FORMAT,
        "request": {
            "version": request.version,
            "system_sha256": tirads._sha(request.system, None),
            "schema_sha256": tirads._sha(tirads._canon(request.schema), None),
            "few_shot_sha256": tirads._sha(tirads._canon(list(request.few_shot)), None),
            "options": request.options,
        },
    }


def view_snapshot(view: ReportRead) -> dict[str, Any]:
    """What the physician sees: results and text in full, the rest as hashes."""
    assert view.lungrads is not None
    tirads._Scrub(view)
    switch = view.template_switch
    return {
        "template": view.template_id
        if switch is None
        else f"{switch.from_template_id}->{switch.to_template_id}",
        "slm": f"{view.slm.state.value} filled={view.slm.filled}",
        "lungrads": view.lungrads.model_dump(mode="json"),
        "nodules": [n.lungrads.model_dump(mode="json") for n in view.nodules if n.lungrads],
        "issues": [f"{i.severity.value[0].upper()}:{i.code}@{i.field}" for i in view.issues],
        "defaults_in_use": view.report.defaults_in_use,
        "printed": tirads.printed_text(view),
        "sha": {
            "report": tirads._sha(tirads._canon(view.report.model_dump(mode="json"))),
            **tirads._view_shas(view),
        },
    }


def _signed(service: ReportService, rid: str) -> dict[str, Any]:
    try:
        return view_snapshot(service.finalize(rid))
    except FinalizationBlockedError as err:
        return {"blocked": [i["code"] for i in err.details["issues"]]}


def _create(service: ReportService, store: SqlStore, name: str, template: str) -> str:
    patient = tirads._new_patient(store, name)
    body = ReportCreate(patient_id=patient, template_id=template, form_id=FORM_ID)
    return service.create(body).id


def case_snapshot(service: ReportService, store: SqlStore, case: Case) -> dict[str, Any]:
    """The draft before and after the LLM answer, then the signed report."""
    rid = _create(service, store, case.id, case.template)
    for line in case.lines:
        service.add_segment(rid, line, SegmentSource.TYPED)
    waiting = service.get(rid)
    report = store.get_report(rid)
    assert report is not None
    stored = [s.text for s in report.state.transcript]
    digest = transcript_hash(stored)
    assert digest is not None
    request = app_request(service)
    record = SlmRecord(
        transcript_hash=digest,
        model=tirads.GOLD_MODEL,
        request_version=request.version,
        lungrads_extraction=LungExtraction.model_validate(case.answer),
        finished_at=tirads.FIXED_TIME,
        duration_s=0.0,
    )
    service.store_slm_result(rid, record)
    return {
        "kind": "case",
        "id": case.id,
        "slm_messages_sha": tirads._sha(
            tirads._canon(request.messages(slm_input(stored, level_shorthand=False, years=True)))
        ),
        "without_answer_sha": tirads._sha(tirads._canon(view_snapshot(waiting))),
        "draft": view_snapshot(service.get(rid)),
        "signed": _signed(service, rid),
    }


def by_hand_snapshot(service: ReportService, store: SqlStore) -> dict[str, Any]:
    """A case filled, confirmed, signed and reopened by the physician, with its history."""
    rid = _create(service, store, "by-hand", "lungrads-normal")
    service.set_override(rid, "exam.comparison", OverrideWrite(value="none"))
    service.set_override(rid, "lungs.nodule_count", OverrideWrite(value="single"))
    nodule = service.add_nodule(rid).nodules[-1]
    values: Values = {"attenuation": "solid", "lobe": "right_upper", "size": _dims(9, 7)}
    for key, value in values.items():
        service.set_override(
            rid,
            f"nodules.{nodule.id}.{key}",
            OverrideWrite(value=value, nodule_anchor=nodule.anchor),
        )
    service.set_override(rid, "incidental.significant", OverrideWrite(value=True))
    service.set_override(rid, "impression.category", OverrideWrite(value="3"))
    service.confirm(rid, ConfirmationKind.DEFAULTS)
    draft = view_snapshot(service.get(rid))
    signed = _signed(service, rid)
    service.reopen(rid)
    return {
        "kind": "case",
        "id": "by-hand",
        "draft": draft,
        "signed": signed,
        "reopened_sha": tirads._sha(tirads._canon(view_snapshot(service.get(rid)))),
        "events": [f"{e.kind}: {e.summary}" for e in reversed(service.events(rid))],
    }


def build_golden() -> list[dict[str, Any]]:
    """The whole snapshot: the shared record, then one record per case."""
    service, store = new_service()
    try:
        return [
            shared_snapshot(service),
            *(case_snapshot(service, store, c) for c in CASES),
            by_hand_snapshot(service, store),
        ]
    finally:
        store.close()


def main() -> int:
    """Compare (default) or rewrite (--write)."""
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0] if __doc__ else None)
    ap.add_argument("--write", action="store_true", help="rewrite the fixture")
    records = build_golden()
    if ap.parse_args().write:
        FIXTURE_PATH.write_text(tirads.to_jsonl(records), encoding="utf-8", newline="\n")
        print(f"wrote {FIXTURE_PATH.relative_to(REPO_ROOT)}: {len(records) - 1} cases")
        return 0
    diffs = tirads.diff_golden(tirads.read_fixture(FIXTURE_PATH), records)
    print("\n".join(diffs) or "golden snapshot unchanged")
    return 1 if diffs else 0


if __name__ == "__main__":
    raise SystemExit(main())
