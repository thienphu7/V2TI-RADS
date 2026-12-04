"""Sign-up, sign-in, the session guard and the voice-data consent record (ADR 0009)."""

from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update

from app.adapters.storage.tables import sessions
from app.core.config import Settings
from app.core.passwords import hash_password, verify_password
from app.main import create_app
from app.messages.consent import PURPOSE_MODEL_TRAINING, PURPOSE_VOICE_PROFILE, build_voice_notice
from tests.conftest import TEST_USER, decide_voice_consent
from tests.helpers import API

NEW_USER = {"username": "bs.lan", "full_name": "Nguyễn Thị Lan", "password": "mot-mat-khau-dai"}
PURPOSES = [PURPOSE_VOICE_PROFILE, PURPOSE_MODEL_TRAINING]


def _login(client: TestClient, password: str = TEST_USER["password"]):
    return client.post(
        f"{API}/auth/session", json={"username": TEST_USER["username"], "password": password}
    )


_decide = decide_voice_consent


# -- passwords ---------------------------------------------------------------------
def test_password_hash_is_salted_and_verifiable() -> None:
    first, second = hash_password("bi-mat-12345", 16), hash_password("bi-mat-12345", 16)
    assert first != second
    assert "bi-mat-12345" not in first
    assert verify_password("bi-mat-12345", first)
    assert not verify_password("bi-mat-12346", first)
    assert not verify_password("bi-mat-12345", "not-a-hash")


# -- sign-up and sign-in -----------------------------------------------------------
def test_sign_up_signs_in_and_owes_a_consent_decision(client: TestClient, store) -> None:
    client.cookies.clear()
    r = client.post(f"{API}/auth/users", json={**NEW_USER, "username": " BS.Lan "})
    assert r.status_code == 201
    body = r.json()
    assert body["user"]["username"] == "bs.lan"
    assert body["consent_pending"] is True
    assert "password" not in str(body)
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert client.get(f"{API}/auth/session").json()["user"]["full_name"] == "Nguyễn Thị Lan"
    stored = store.get_user_by_username("bs.lan")
    assert stored.password_hash.startswith("scrypt$")


def test_sign_up_rejects_a_taken_username_and_a_weak_password(client: TestClient) -> None:
    taken = client.post(f"{API}/auth/users", json={**NEW_USER, "username": TEST_USER["username"]})
    assert (taken.status_code, taken.json()["error"]["code"]) == (409, "USERNAME_TAKEN")
    short = client.post(f"{API}/auth/users", json={**NEW_USER, "password": "ngan"})
    assert (short.status_code, short.json()["error"]["code"]) == (422, "INVALID_PASSWORD")
    same = client.post(
        f"{API}/auth/users",
        json={**NEW_USER, "username": "bacsi.lan.01", "password": "Bacsi.Lan.01"},
    )
    assert same.json()["error"]["code"] == "INVALID_PASSWORD"


def test_sign_in_and_out(client: TestClient) -> None:
    client.cookies.clear()
    assert client.get(f"{API}/auth/session").status_code == 401
    wrong = _login(client, "sai-mat-khau-roi")
    assert (wrong.status_code, wrong.json()["error"]["code"]) == (401, "INVALID_CREDENTIALS")
    unknown = client.post(
        f"{API}/auth/session", json={"username": "khong.co", "password": "sai-mat-khau-roi"}
    )
    assert unknown.json()["error"] == wrong.json()["error"]  # does not reveal which was wrong
    assert _login(client).status_code == 200
    assert client.get(f"{API}/reports").status_code == 200
    assert client.delete(f"{API}/auth/session").status_code == 204
    assert client.get(f"{API}/reports").status_code == 401


def test_repeated_failures_lock_the_username(client: TestClient) -> None:
    client.cookies.clear()
    for _ in range(5):
        assert _login(client, "sai-mat-khau-roi").status_code == 401
    locked = _login(client)  # even the right password waits
    assert (locked.status_code, locked.json()["error"]["code"]) == (429, "LOGIN_THROTTLED")
    assert locked.json()["error"]["details"]["retry_after_s"] > 0


def test_expired_session_is_refused(client: TestClient, store) -> None:
    with store.engine.begin() as conn:
        conn.execute(update(sessions).values(expires_at=datetime.now(UTC) - timedelta(minutes=1)))
    assert client.get(f"{API}/auth/session").status_code == 401


# -- the guard ---------------------------------------------------------------------
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/reports"),
        ("GET", "/patients"),
        ("POST", "/patients/lookup"),
        ("GET", "/templates"),
        ("GET", "/asr/engines"),
        ("PUT", "/asr/active-engine"),
        ("GET", "/consents/voice"),
    ],
)
def test_data_endpoints_need_a_session(client: TestClient, method: str, path: str) -> None:
    client.cookies.clear()
    r = client.request(method, API + path, json={})
    assert (r.status_code, r.json()["error"]["code"]) == (401, "NOT_AUTHENTICATED")


def test_health_and_policy_are_public(client: TestClient) -> None:
    client.cookies.clear()
    assert client.get(f"{API}/health").status_code == 200
    assert client.get(f"{API}/auth/policy").json() == {
        "signup_open": True,
        "signup_code_required": False,
        "password_min_length": 10,
    }


def test_dictation_socket_needs_a_session(client: TestClient) -> None:
    client.cookies.clear()
    with client.websocket_connect(f"{API}/reports/anything/dictation") as ws:
        assert ws.receive_json()["code"] == "NOT_AUTHENTICATED"


# -- sign-up policy ----------------------------------------------------------------
def _app_client(store, **overrides) -> TestClient:
    settings = Settings(
        seed_demo=False, asr_preload=False, ui_dir="__none__", auth_scrypt_n=2**4, **overrides
    )
    return TestClient(create_app(settings=settings, store=store))


def test_sign_up_is_closed_outside_dev_without_a_code(store) -> None:
    with _app_client(store, env="prod", signup_code="") as c:
        assert c.get(f"{API}/auth/policy").json()["signup_open"] is False
        r = c.post(f"{API}/auth/users", json=NEW_USER)
        assert (r.status_code, r.json()["error"]["code"]) == (403, "SIGNUP_CLOSED")


def test_sign_up_needs_the_department_code(store) -> None:
    with _app_client(store, env="prod", signup_code="khoa-cdha-2026") as c:
        assert c.get(f"{API}/auth/policy").json()["signup_code_required"] is True
        r = c.post(f"{API}/auth/users", json={**NEW_USER, "signup_code": "doan-mo"})
        assert (r.status_code, r.json()["error"]["code"]) == (403, "SIGNUP_CODE_INVALID")
        ok = c.post(f"{API}/auth/users", json={**NEW_USER, "signup_code": "khoa-cdha-2026"})
        assert ok.status_code == 201


# -- consent -----------------------------------------------------------------------
def test_notice_says_what_the_law_asks_for(client: TestClient) -> None:
    view = client.get(f"{API}/consents/voice").json()
    notice = view["notice"]
    assert "dữ liệu cá nhân nhạy cảm" in notice["sensitive_notice"]
    assert "356/2025" in notice["sensitive_notice"]
    assert [p["id"] for p in notice["purposes"]] == PURPOSES
    headings = [s["heading"] for s in notice["sections"]]
    for needed in ("Dữ liệu được xử lý", "Bên kiểm soát và xử lý dữ liệu", "Quyền của anh/chị"):
        assert needed in headings
    assert view["status"] == dict.fromkeys(PURPOSES, "pending")
    assert view["pending"] is True and view["history"] == []


def test_each_purpose_is_decided_on_its_own_and_recorded(client: TestClient, store) -> None:
    before = datetime.now(UTC)
    r = _decide(client, voice_profile="granted", voice_model_training="declined")
    assert r.status_code == 200
    view = r.json()
    assert view["status"] == {"voice_profile": "granted", "voice_model_training": "declined"}
    assert view["pending"] is False
    assert client.get(f"{API}/auth/session").json()["consent_pending"] is False
    assert len(view["history"]) == 2
    record = next(h for h in view["history"] if h["purpose"] == "voice_profile")
    assert datetime.fromisoformat(record["at"]) >= before
    assert record["notice_sha256"] == view["notice"]["sha256"]
    # who agreed, how, and the exact text agreed to are kept with the decision
    proof = store.get_consent_evidence(record["id"])
    assert proof["evidence"]["username"] == TEST_USER["username"]
    assert proof["evidence"]["full_name"] == TEST_USER["full_name"]
    assert proof["evidence"]["method"] == "web_form"
    assert {"ip", "user_agent"} <= set(proof["evidence"])
    assert proof["notice"] == view["notice"]


def test_no_decision_is_assumed(client: TestClient) -> None:
    missing = _decide(client, voice_profile="granted")
    assert (missing.status_code, missing.json()["error"]["code"]) == (422, "INVALID_CONSENT")
    extra = _decide(
        client, voice_profile="granted", voice_model_training="granted", other="granted"
    )
    assert extra.json()["error"]["code"] == "INVALID_CONSENT"
    assert client.get(f"{API}/consents/voice").json()["history"] == []


def test_withdrawal_is_a_new_record_and_keeps_the_grant(client: TestClient) -> None:
    _decide(client, voice_profile="granted", voice_model_training="granted")
    view = _decide(client, voice_profile="declined", voice_model_training="granted").json()
    assert view["status"] == {"voice_profile": "withdrawn", "voice_model_training": "granted"}
    profile = [h["decision"] for h in view["history"] if h["purpose"] == "voice_profile"]
    assert profile == ["withdrawn", "granted"]  # newest first; nothing was overwritten
    # repeating the same answers adds nothing
    again = _decide(client, voice_profile="declined", voice_model_training="granted").json()
    assert len(again["history"]) == len(view["history"])


def test_decision_on_an_old_notice_is_refused(client: TestClient) -> None:
    r = client.post(
        f"{API}/consents/voice",
        json={"notice_sha256": "0" * 64, "decisions": dict.fromkeys(PURPOSES, "granted")},
    )
    assert (r.status_code, r.json()["error"]["code"]) == (409, "CONSENT_NOTICE_OUTDATED")


def test_a_changed_notice_asks_again(store) -> None:
    with _app_client(store, env="dev") as c:
        c.post(f"{API}/auth/users", json=NEW_USER)
        _decide(c, voice_profile="granted", voice_model_training="granted")
    # the controller's name is part of the notice: changing it is a new notice
    assert build_voice_notice("A").sha256 != build_voice_notice("B").sha256
    with _app_client(store, env="dev", data_controller="Pháp nhân khác") as c:
        login = c.post(
            f"{API}/auth/session",
            json={"username": NEW_USER["username"], "password": NEW_USER["password"]},
        )
        assert login.json()["consent_pending"] is True
        view = c.get(f"{API}/consents/voice").json()
        assert view["status"] == dict.fromkeys(PURPOSES, "pending")
        assert len(view["history"]) == 2  # the earlier decisions stay on record


def test_consent_is_per_user(client: TestClient) -> None:
    _decide(client, voice_profile="granted", voice_model_training="granted")
    client.cookies.clear()
    client.post(f"{API}/auth/users", json=NEW_USER)
    assert client.get(f"{API}/consents/voice").json()["history"] == []


def test_the_online_demo_shows_its_own_notice_banner_and_header(store) -> None:
    feedback = "https://forms.gle/example"
    demo = {"demo_mode": True, "feedback_url": feedback, "consent_notice": "cloud_demo"}
    with _app_client(store, env="dev", **demo) as c:
        # public, so the banner shows before sign-in
        assert c.get(f"{API}/deployment").json() == {"demo": True, "feedback_url": feedback}
        assert c.post(f"{API}/auth/users", json=NEW_USER).status_code == 201
        notice = c.get(f"{API}/consents/voice").json()["notice"]
        assert notice["sha256"] == build_voice_notice("", "cloud_demo").sha256
        header = c.get(f"{API}/report-header").json()
        assert "THỬ NGHIỆM" in header["hospital"] and "TIMES CITY" not in header["hospital"]
        assert header["logo"] == "assets/v2t-logo.svg"
