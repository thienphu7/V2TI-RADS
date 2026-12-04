from fastapi.testclient import TestClient

from app.main import app


def test_health_returns_ok() -> None:
    response = TestClient(app).get("/api/v1/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_version_names_the_dictation_vad(client) -> None:
    # injected (fake) engines always get the energy VAD; real ones get Silero by default
    assert client.get("/api/v1/version").json()["asr_vad"] == "energy"


def test_a_hospital_deployment_is_not_a_demo(client) -> None:
    assert client.get("/api/v1/deployment").json() == {"demo": False, "feedback_url": ""}
    assert "TIMES CITY" in client.get("/api/v1/report-header").json()["hospital"]
