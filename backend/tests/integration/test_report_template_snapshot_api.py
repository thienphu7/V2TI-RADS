"""QA-02 over HTTP: a finalized report survives edits and deletion of its custom template."""

from fastapi.testclient import TestClient

from app.adapters.asr.fake import FakeAsrEngine
from app.core.config import Settings
from app.main import create_app
from app.schemas.asr import EngineMode
from app.services.asr_engines import AsrEngineManager, EngineSlot

API = "/api/v1"
FULL = [
    "thùy phải kích thước 11 17 59",
    "thùy trái 14 nhân 9 nhân 38",
    "thùy trái 1 phần 3 giữa có nhân đặc tăng âm",
    "bờ đều giới hạn rõ trục song song bên trong có vôi hóa thô",
    "KT 11 chấm 3 nhân 10 chấm 3 nhân 9 chấm 2 tirads 4",
    "hai bên không thấy hạch bệnh lý",
    "kết luận nhân tăng âm thùy trái T4",
]


def template_payload(client, marker: str) -> dict:
    base = next(t for t in client.get(f"{API}/templates").json() if t["id"] == "nodule")
    block = {"type": "custom", "title": "Kiểm thử", "enabled": True, "text": marker}
    return {
        "name": "QA-02",
        "kind": "custom",
        "technique": base["technique"],
        "phrases": base["phrases"],
        "blocks": [*base["blocks"], block],
    }


def new_case(client, template_id: str) -> str:
    body = {"patient_id": "p-demo-01", "template_id": template_id}
    res = client.post(f"{API}/reports", json=body)
    assert res.status_code == 201, res.text
    rid = res.json()["id"]
    for line in FULL:
        res = client.post(f"{API}/reports/{rid}/transcript-segments", json={"text": line})
        assert res.status_code == 201, res.text
    return rid


def signed(view: dict) -> tuple:
    return view["report"]["sections"], view["status"], view["finalized_at"]


def finalized_case(client) -> tuple[str, str, tuple]:
    res = client.post(f"{API}/templates", json=template_payload(client, "QA-V1"))
    assert res.status_code == 201, res.text
    tid = res.json()["id"]
    rid = new_case(client, tid)
    res = client.post(f"{API}/reports/{rid}/finalization")
    assert res.status_code == 200, res.text
    view = client.get(f"{API}/reports/{rid}").json()
    assert "QA-V1" in str(view["report"]["sections"])
    return tid, rid, signed(view)


def test_template_update_does_not_change_finalized_report(client) -> None:
    tid, a, before = finalized_case(client)
    control = new_case(client, "nodule")

    res = client.put(f"{API}/templates/{tid}", json=template_payload(client, "QA-V2"))
    assert res.status_code == 200

    res = client.get(f"{API}/reports/{a}")
    assert res.status_code == 200
    assert signed(res.json()) == before
    listed = client.get(f"{API}/reports")
    assert listed.status_code == 200
    assert {a, control} <= {r["id"] for r in listed.json()}


def test_template_deletion_keeps_finalized_report_and_case_list_readable(client) -> None:
    tid, a, before = finalized_case(client)
    control = new_case(client, "nodule")

    assert client.delete(f"{API}/templates/{tid}").status_code == 204
    assert tid not in {t["id"] for t in client.get(f"{API}/templates").json()}

    res = client.get(f"{API}/reports/{a}")
    assert res.status_code == 200
    assert signed(res.json()) == before
    listed = client.get(f"{API}/reports")
    assert listed.status_code == 200
    assert {a, control} <= {r["id"] for r in listed.json()}
    assert client.get(f"{API}/reports/{control}").status_code == 200


def make_legacy(store, rid: str) -> None:
    report = store.get_report(rid)
    report.state.template_snapshot = None
    store.save_report(report)


def test_earlier_finalized_report_without_template_returns_409_and_stays_listed(
    client, store
) -> None:
    tid, a, _ = finalized_case(client)
    make_legacy(store, a)
    assert client.delete(f"{API}/templates/{tid}").status_code == 204

    res = client.get(f"{API}/reports/{a}")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "REPORT_TEMPLATE_MISSING"
    listed = client.get(f"{API}/reports")
    assert listed.status_code == 200
    assert a in {r["id"] for r in listed.json()}


def test_restart_freezes_earlier_finalized_reports(client, store) -> None:
    tid, a, before = finalized_case(client)
    make_legacy(store, a)
    engines = AsrEngineManager(
        [
            EngineSlot(
                mode=EngineMode.FAST,
                label="Fake",
                model="fake",
                device="CPU",
                factory=lambda: FakeAsrEngine("thùy phải có nhân"),
            )
        ],
        EngineMode.FAST,
    )
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
    )

    with TestClient(create_app(settings=settings, store=store, engines=engines)) as restarted:
        res = restarted.put(f"{API}/templates/{tid}", json=template_payload(restarted, "QA-V2"))
        assert res.status_code == 200
        assert signed(restarted.get(f"{API}/reports/{a}").json()) == before
