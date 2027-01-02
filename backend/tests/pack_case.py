"""A case of a form made from a pack, read by a fake LLM and driven over the API."""

import json
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.slm.fake import FakeSlmClient
from app.core.config import Settings
from app.main import create_app
from tests.helpers import API


@dataclass
class PackCase:
    """One report, and how a physician changes it."""

    client: TestClient
    id: str

    def view(self) -> dict[str, Any]:
        """The report as the screen gets it."""
        return dict(self.client.get(f"{API}/reports/{self.id}").json())

    def put(self, path: str, value: Any) -> dict[str, Any]:
        """A value the physician sets, or confirms."""
        url = f"{API}/reports/{self.id}/overrides/{path}"
        res = self.client.put(url, json={"value": value})
        assert res.status_code == 200, res.text
        return dict(res.json())

    def text(self, key: str) -> str:
        """One section of the printed report."""
        section = next(s for s in self.view()["report"]["sections"] if s["key"] == key)
        return "\n".join("".join(s["text"] for s in x["spans"]) for x in section["lines"])

    def codes(self, severity: str | None = None) -> set[str]:
        """Codes of the reminders, or of those of one severity."""
        issues = self.view()["issues"]
        return {i["code"] for i in issues if severity in (None, i["severity"])}


def _values(values: dict[str, Any]) -> dict[str, Any]:
    return {k.replace("__", "."): {"value": v, "quote": None} for k, v in values.items()}


Read = Callable[..., PackCase]


@pytest.fixture
def read(store, form: str) -> Iterator[Read]:
    """``read({exam values}, {lesion values}, ...)``: a case of the module's ``form`` fixture."""
    opened: list[TestClient] = []

    def start(exam: dict[str, Any], *lesions: dict[str, Any]) -> PackCase:
        nodules = [{"quote": None, "fields": _values(n)} for n in lesions]
        answer = {"schema_version": "0.1", "fields": _values(exam), "nodules": nodules}
        settings = Settings(
            auth_required=False, seed_demo=False, asr_preload=False, ui_dir="__none__",
            slm_backend="off", slm_debounce_s=0, env="dev", forms=f"tirads-acr-2017,{form}",
        )  # fmt: skip
        app = create_app(
            settings=settings, store=store, slm_client=FakeSlmClient(json.dumps(answer))
        )
        client = TestClient(app)
        client.__enter__()
        opened.append(client)
        listed = client.get(f"{API}/templates", params={"form": form}).json()
        body = {"patient_id": "p-demo-01", "form_id": form}
        body["template_id"] = next(t["id"] for t in listed if t["kind"] == "normal")
        case = PackCase(client, client.post(f"{API}/reports", json=body).json()["id"])
        said = client.post(f"{API}/reports/{case.id}/transcript-segments", json={"text": "lời đọc"})
        assert said.status_code == 201, said.text
        for _ in range(200):
            if case.view()["slm"]["state"] in ("ready", "error"):
                break
            time.sleep(0.02)
        assert case.view()["slm"]["state"] == "ready"
        return case

    yield start
    for client in opened:
        client.__exit__(None, None, None)
