"""The public API contract and each form's field definitions stay as committed.

The fixtures are the reference for clients of ``/api/v1``. A refactoring must not change them.
For an intended API change, run this file as a script to rewrite them and review the diff:

  .venv/Scripts/python.exe backend/tests/integration/test_api_baseline.py
"""

import json
import sys
from pathlib import Path
from typing import Any

BACKEND = Path(__file__).resolve().parents[2]
if str(BACKEND) not in sys.path:  # run as a script, outside pytest
    sys.path.insert(0, str(BACKEND))

from fastapi.testclient import TestClient  # noqa: E402

from app.adapters.storage import migrations  # noqa: E402
from app.adapters.storage.sql import SqlStore  # noqa: E402
from app.core.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

FIXTURES = BACKEND / "tests" / "fixtures" / "api"
FORMS = ("tirads-acr-2017", "lungrads-2022")


def current() -> dict[str, Any]:
    """The documents by fixture name, from an app that offers every form."""
    settings = Settings(
        _env_file=None,
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        forms=",".join(FORMS),
    )
    store = SqlStore.from_url("sqlite://")
    migrations.upgrade(store.engine)
    app = create_app(settings=settings, store=store)
    docs = {"openapi": app.openapi()}
    with TestClient(app) as client:
        for form in FORMS:
            res = client.get("/api/v1/field-definitions", params={"form": form})
            assert res.status_code == 200, res.text
            docs[f"field_definitions.{form}"] = res.json()
    return docs


def dump(doc: Any) -> str:
    return json.dumps(doc, ensure_ascii=False, sort_keys=True, indent=1) + "\n"


def test_the_api_contract_is_unchanged() -> None:
    for name, doc in current().items():
        expected = (FIXTURES / f"{name}.json").read_text(encoding="utf-8")
        assert dump(doc) == expected, f"{name} changed; see this file's docstring"


if __name__ == "__main__":
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, doc in current().items():
        (FIXTURES / f"{name}.json").write_text(dump(doc), encoding="utf-8", newline="\n")
