"""New-case intake by PID (ADR 0008): the physician types a PID, the record comes from the
patient directory, and patients are registered only where the directory allows it."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.services.seed import PATIENTS

LAN = PATIENTS[0]


def test_directory_reports_local_source(client) -> None:
    info = client.get("/api/v1/patient-directory").json()
    assert info == {"source": "local", "can_list": True, "can_register": True}


def test_lookup_by_pid_returns_the_record_and_is_logged(client, store) -> None:
    r = client.post("/api/v1/patients/lookup", json={"pid": LAN.pid})
    assert r.status_code == 200
    assert r.json()["full_name"] == LAN.full_name
    assert store.list_patient_access(LAN.id) == [("lookup", LAN.id)]


def test_unknown_pid_is_404_and_logged_without_the_pid(client, store) -> None:
    r = client.post("/api/v1/patients/lookup", json={"pid": 99999999})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "PATIENT_NOT_FOUND"
    assert "99999999" not in r.text
    assert store.list_patient_access() == [("lookup", None)]


@pytest.mark.parametrize("pid", [0, -5, 10**13, "abc"])
def test_invalid_pid_is_rejected(client, pid) -> None:
    assert client.post("/api/v1/patients/lookup", json={"pid": pid}).status_code == 422


def test_registered_patient_can_be_found_and_gets_a_case(client, store) -> None:
    body = {
        "pid": 31000001,
        "full_name": "  Trần   Thị Bình ",
        "gender": "female",
        "date_of_birth": "1980-05-04",
    }
    r = client.post("/api/v1/patients", json=body)
    assert r.status_code == 201
    created = r.json()
    assert created["full_name"] == "Trần Thị Bình"
    assert created["id"].startswith("p-")
    found = client.post("/api/v1/patients/lookup", json={"pid": 31000001}).json()
    assert found["id"] == created["id"]
    case = client.post("/api/v1/reports", json={"patient_id": created["id"]})
    assert case.status_code == 201
    assert ("register", created["id"]) in store.list_patient_access(created["id"])


def test_duplicate_pid_is_409(client) -> None:
    body = {"pid": LAN.pid, "full_name": "Ai Đó", "gender": "male", "date_of_birth": "1970-01-01"}
    r = client.post("/api/v1/patients", json=body)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "PATIENT_EXISTS"


@pytest.mark.parametrize(
    "change",
    [{"full_name": " "}, {"date_of_birth": "2999-01-01"}, {"date_of_birth": "1850-01-01"},
     {"gender": "other"}],
)  # fmt: skip
def test_invalid_registration_is_422(client, change) -> None:
    body = {"pid": 31000002, "full_name": "Ai Đó", "gender": "male", "date_of_birth": "1970-01-01"}
    assert client.post("/api/v1/patients", json={**body, **change}).status_code == 422


@pytest.fixture
def his_like_client(store) -> Iterator[TestClient]:
    """A deployment where patients come from the hospital system: registration is off."""
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        patient_registration=False,
    )
    with TestClient(create_app(settings=settings, store=store)) as c:
        yield c


def test_registration_can_be_switched_off(his_like_client) -> None:
    info = his_like_client.get("/api/v1/patient-directory").json()
    assert info["can_register"] is False
    body = {"pid": 31000003, "full_name": "Ai Đó", "gender": "male", "date_of_birth": "1970-01-01"}
    r = his_like_client.post("/api/v1/patients", json=body)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "PATIENT_REGISTRATION_DISABLED"


def test_unsupported_source_fails_at_start(store) -> None:
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        patient_source="his",
    )
    with (
        pytest.raises(ValueError, match="V2T_PATIENT_SOURCE"),
        TestClient(create_app(settings=settings, store=store)),
    ):
        pass
