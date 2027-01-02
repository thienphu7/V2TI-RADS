"""Every RADS system goes through the same case, over the API, from opening to signing.

A system added to ``registry.FACTORIES`` is picked up here by itself; it only needs a ``Sample``.
``fake-rads-1`` (``fake_rads.py``) is registered by these tests alone: it shows that adding a
system needs no change in shared code.
"""

import json
import shutil
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.slm.fake import FakeSlmClient
from app.core.config import Settings
from app.forms import LUNGRADS_2026_FORM_ID, LUNGRADS_FORM_ID, TIRADS_FORM_ID
from app.main import create_app
from app.schemas.extraction import Location, Nodule, NoduleSize, TiradsExtraction
from app.services.rads import registry
from app.services.rads.registry import RadsContext, RadsRegistry
from app.services.reports import load_rules
from tests.contract.fake_rads import FAKE_FORM_ID, FakeSystem
from tests.helpers import API, sign

DATA_FORMS = Path("data/forms")
FAKE_PACK = Path(__file__).parents[1] / "fixtures" / "forms" / FAKE_FORM_ID


@dataclass(frozen=True)
class Sample:
    """A synthetic dictation with one nodule, and the LLM answer it stands for."""

    line: str
    answer: dict[str, Any]
    normal_template: str
    nodule_template: str
    # a report field and a nodule field with a value the physician sets, and one that is invalid
    exam_field: tuple[str, Any]
    nodule_field: tuple[str, Any]
    invalid: tuple[str, Any]
    category: str | None  # of the case-list row once those two values are set
    lesion_category: str | None = None  # of the nodule, for a system that answers with `result`


def _said(**values: Any) -> dict[str, Any]:
    return {k: {"value": v, "quote": None} for k, v in values.items()}


SAMPLES = {
    "tirads-acr-2017": Sample(
        "thùy phải 1/3 giữa có nhân đặc giảm âm kích thước 12 x 11 x 9 mm",
        TiradsExtraction(
            nodules=[
                Nodule(
                    nodule_id=1,
                    location=Location(lobe="right", segment="middle"),
                    size=NoduleSize(length_mm=12, width_mm=11, ap_mm=9),
                    composition={"value": "solid"},
                )
            ]
        ).model_dump(mode="json"),
        "normal",
        "nodule",
        ("gland.vascularity", "normal"),
        ("shape", "wider_than_tall"),
        ("shape", "round"),
        None,
    ),
    "lungrads-2022": Sample(
        "không có phim cũ, một nốt đặc thùy trên phổi phải 9 x 7 mm",
        {
            "schema_version": "0.1",
            "fields": _said(**{"exam.comparison": "none", "lungs.nodule_count": "single"}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(
                        lobe="right_upper",
                        attenuation="solid",
                        size={"long_mm": 9, "short_mm": 7},
                        evolution="baseline",
                    ),
                }
            ],
        },
        "lungrads-normal",
        "lungrads-nodule",
        ("exam.image_quality", "good"),
        ("margin", "smooth"),
        ("margin", "square"),
        "4A",
    ),
    "lungrads-2026": Sample(
        "không có phim cũ, một nốt đặc thùy trên phổi phải 9 x 7 mm",
        {
            "schema_version": "0.1",
            "fields": _said(**{"exam.comparison": "none", "lungs.nodule_count": "single"}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(
                        lobe="right_upper",
                        attenuation="solid",
                        size={"long_mm": 9, "short_mm": 7},
                        evolution="baseline",
                    ),
                }
            ],
        },
        "lungrads-2026-normal",
        "lungrads-2026-nodule",
        ("exam.image_quality", "good"),
        ("margin", "smooth"),
        ("margin", "square"),
        "4A",
    ),
    "pirads-2-1": Sample(
        "vùng ngoại vi bên phải có ổ 9 x 7 mm, T2 4 điểm, khuếch tán 3 điểm",
        {
            "schema_version": "0.1",
            "fields": _said(**{"exam.protocol": "mpmri"}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(
                        zone="peripheral",
                        side="right",
                        size={"long_mm": 9, "short_mm": 7},
                        t2w="4",
                        dwi="3",
                    ),
                }
            ],
        },
        "pirads-normal",
        "pirads-lesion",
        ("exam.image_quality", "adequate"),
        ("dwi", "4"),
        ("dwi", "6"),
        "4",
        "4",
    ),
    "birads-mg-2025": Sample(
        "mật độ C, vú phải có khối bờ tua gai 22 mm, BI-RADS 4",
        {
            "schema_version": "0.1",
            "fields": _said(**{"tissue.density": "C", "impression.category": "4"}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(side="right", type="mass", size={"long_mm": 22}),
                }
            ],
        },
        "birads-mg-normal",
        "birads-mg-lesion",
        ("impression.category", "4C"),
        ("margin", "spiculated"),
        ("margin", "square"),
        "4C",
    ),
    "birads-us-2025": Sample(
        "vú phải 10 giờ có khối giảm âm bờ tua gai 14 x 12 mm, BI-RADS 4",
        {
            "schema_version": "0.1",
            "fields": _said(**{"impression.category": "4"}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(
                        side="right",
                        clock="10",
                        type="mass",
                        size={"length_mm": 14, "width_mm": 12},
                    ),
                }
            ],
        },
        "birads-us-normal",
        "birads-us-lesion",
        ("impression.category", "4C"),
        ("margin", "spiculated"),
        ("margin", "square"),
        "4C",
    ),
    "lirads-ctmr-2018": Sample(
        "xơ gan, hạ phân thùy 7 có khối 28 mm ngấm thuốc mạnh thì động mạch, thải thuốc",
        {
            "schema_version": "0.1",
            "fields": _said(**{"exam.risk": ["cirrhosis"]}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(
                        segment=["s7"],
                        size={"long_mm": 28},
                        aphe="nonrim",
                        washout="nonperipheral",
                    ),
                }
            ],
        },
        "lirads-normal",
        "lirads-lesion",
        ("exam.image_quality", "adequate"),
        ("status", "untreated"),
        ("status", "unheard"),
        "LR-5",
        "LR-5",
    ),
    "orads-us-2022": Sample(
        "buồng trứng phải có nang một thùy thành nhẵn 40 x 30 x 30 mm",
        {
            "schema_version": "0.1",
            "fields": _said(**{"ovary_right.status": "lesion"}),
            "nodules": [
                {
                    "quote": None,
                    "fields": _said(
                        side="right",
                        type="unilocular",
                        size={"length_mm": 40, "width_mm": 30, "height_mm": 30},
                    ),
                }
            ],
        },
        "orads-normal",
        "orads-lesion",
        ("exam.menopause", "pre"),
        ("contour", "smooth"),
        ("contour", "round"),
        "2",
        "2",
    ),
    FAKE_FORM_ID: Sample(
        "one worrying nodule",
        {
            "schema_version": "0.1",
            "fields": _said(**{"exam.quality": "poor"}),
            "nodules": [{"quote": None, "fields": _said(size={"long_mm": 5}, risk="low")}],
        },
        "fake-normal",
        "fake-nodule",
        ("exam.quality", "good"),
        ("risk", "high"),
        ("risk", "unheard"),
        "2",
        "2",
    ),
}


@pytest.fixture(autouse=True)
def forms_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The real packs plus the made-up one, whose system is registered for the test."""
    root = tmp_path / "forms"
    shutil.copytree(DATA_FORMS, root)
    shutil.copytree(FAKE_PACK, root / FAKE_FORM_ID)
    monkeypatch.setitem(
        registry.FACTORIES, FAKE_FORM_ID, lambda c: FakeSystem(c.forms_root, FAKE_FORM_ID)
    )
    return root


@dataclass
class Case:
    """One report of ``form_id`` driven over HTTP."""

    client: TestClient
    form_id: str
    id: str

    def call(self, method: str, path: str = "", status: int = 200, **body: Any) -> Any:
        url = f"{API}/reports/{self.id}{path}"
        res = self.client.request(method, url, json=body or None)
        assert res.status_code == status, res.text
        return res.json()

    def view(self) -> dict[str, Any]:
        return self.call("GET")

    def dictate(self, line: str) -> dict[str, Any]:
        """Type a line and wait until the LLM's answer for it is in the draft."""
        self.call("POST", "/transcript-segments", 201, text=line)
        for _ in range(200):
            view = self.view()
            if view["slm"]["state"] in ("ready", "error"):
                return view
            time.sleep(0.02)
        raise AssertionError(f"no LLM answer: {view['slm']}")

    def row(self) -> dict[str, Any]:
        rows = self.client.get(f"{API}/reports", params={"form": self.form_id}).json()
        return next(r for r in rows if r["id"] == self.id)


@pytest.fixture
def client(store, forms_dir: Path, form_id: str) -> Iterator[TestClient]:
    settings = Settings(
        auth_required=False,
        seed_demo=False,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        slm_debounce_s=0,
        env="dev",
        forms=",".join(SAMPLES),
        forms_dir=str(forms_dir),
    )
    fake = FakeSlmClient(json.dumps(SAMPLES[form_id].answer))
    with TestClient(create_app(settings=settings, store=store, slm_client=fake)) as c:
        yield c


def open_case(client: TestClient, form_id: str, template_id: str) -> Case:
    body = {"patient_id": "p-demo-01", "template_id": template_id, "form_id": form_id}
    res = client.post(f"{API}/reports", json=body)
    assert res.status_code == 201, res.text
    return Case(client, form_id, res.json()["id"])


def test_every_registered_system_is_tested() -> None:
    assert set(SAMPLES) == set(registry.FACTORIES)


# these two answer with fields of their own; every later one with `result`
BEFORE_RESULT = {TIRADS_FORM_ID, LUNGRADS_FORM_ID, LUNGRADS_2026_FORM_ID}
every_system = pytest.mark.parametrize("form_id", SAMPLES)


@every_system
def test_the_system_describes_every_field_of_its_form(forms_dir: Path, form_id: str) -> None:
    system = RadsRegistry(RadsContext(forms_dir, load_rules()), [form_id]).get(form_id)
    assert system is not None and system.form_id == form_id == system.registry.form_id
    paths = [*system.registry.report, *(f"nodules.1.{k}" for k in system.registry.lesion)]
    assert [p for p in paths if system.label(p) == p] == []
    defined = system.field_definitions()
    assert {"fields", "layout", "rules_version"} <= set(defined)
    assert defined["fields"]
    assert system.reader().answer == system.answer
    assert system.keyterms()  # words the cloud speech engine is told to expect


@every_system
def test_the_form_is_offered_with_its_own_templates(client: TestClient, form_id: str) -> None:
    form = next(f for f in client.get(f"{API}/forms").json() if f["id"] == form_id)
    assert form["ready"] is True
    assert client.get(f"{API}/field-definitions", params={"form": form_id}).status_code == 200
    templates = client.get(f"{API}/templates", params={"form": form_id}).json()
    sample = SAMPLES[form_id]
    assert {sample.normal_template, sample.nodule_template} <= {t["id"] for t in templates}
    assert {t["form_id"] for t in templates} == {form_id}
    built_in = client.delete(f"{API}/templates/{sample.normal_template}")
    assert built_in.json()["error"]["code"] == "TEMPLATE_READ_ONLY"


@every_system
def test_a_physicians_template_from_first_to_last(client: TestClient, form_id: str) -> None:
    """Made from a built-in one, used, changed, deleted: a signed report stays as it was."""
    sample = SAMPLES[form_id]
    url, form = f"{API}/templates", {"form": form_id}
    source = next(
        t for t in client.get(url, params=form).json() if t["id"] == sample.nodule_template
    )
    body = {**source, "name": "Mẫu của khoa", "technique": "Kỹ thuật A.", "phrases": {}}
    made = client.post(url, json=body)
    assert made.status_code == 201, made.text
    tpl = made.json()
    assert (tpl["builtin"], tpl["form_id"], tpl["blocks"]) == (False, form_id, source["blocks"])
    assert tpl in client.get(url, params=form).json()

    def technique(case: Case) -> str:
        view = client.get(f"{API}/reports/{case.id}").json()
        section = next(s for s in view["report"]["sections"] if s["key"] == "technique")
        return str(section["lines"][0]["spans"][0]["text"])

    signed, draft = (open_case(client, form_id, tpl["id"]) for _ in range(2))
    seen = {"If-Match": f'"{signed.view()["version"]}"'}
    done = client.post(f"{API}/reports/{signed.id}/finalization", headers=seen)
    assert done.status_code == 200, done.text
    changed = client.put(f"{url}/{tpl['id']}", json={**body, "technique": "Kỹ thuật B."})
    assert changed.status_code == 200, changed.text
    assert (technique(signed), technique(draft)) == ("Kỹ thuật A.", "Kỹ thuật B.")
    assert client.delete(f"{url}/{tpl['id']}").status_code == 204
    assert (technique(signed), technique(draft)) == ("Kỹ thuật A.", "Kỹ thuật B.")


@every_system
def test_a_case_from_dictation_to_signing(client: TestClient, form_id: str) -> None:
    sample = SAMPLES[form_id]
    case = open_case(client, form_id, sample.normal_template)

    view = case.dictate(sample.line)
    assert view["slm"]["state"] == "ready" and view["slm"]["filled"] > 0
    assert len(view["nodules"]) == 1
    assert view["template_id"] == sample.nodule_template  # a first exam with a nodule
    nodule = view["nodules"][0]

    exam_path, exam_value = sample.exam_field
    key, value = sample.nodule_field
    path = f"nodules.{nodule['id']}.{key}"
    case.call("PUT", f"/overrides/{exam_path}", value=exam_value)
    view = case.call("PUT", f"/overrides/{path}", value=value, nodule_anchor=nodule["anchor"])
    assert (view["fields"][path]["value"], view["fields"][path]["status"]) == (value, "confirmed")
    bad_key, bad_value = sample.invalid
    bad = f"/overrides/nodules.{nodule['id']}.{bad_key}"
    assert case.call("PUT", bad, 422, value=bad_value)["error"]["code"] == "INVALID_FIELD"
    assert case.row()["category"] == sample.category
    assert case.row()["nodule_count"] == 1

    view = case.call("PUT", "/section-edits/conclusion", text="typed by hand")
    section = next(s for s in view["report"]["sections"] if s["key"] == "conclusion")
    assert section["edited"] and section["lines"][0]["spans"][0]["text"] == "typed by hand"
    bold = {"spans": [{"text": "bold", "marks": ["bold"]}], "list_kind": "number"}
    view = case.call("PUT", "/section-edits/conclusion", text="", lines=[bold])
    (line,) = next(s for s in view["report"]["sections"] if s["key"] == "conclusion")["lines"]
    assert (line["marker"], line["spans"][0]["marks"]) == ("1.", ["bold"])
    case.call("DELETE", "/section-edits/conclusion")
    case.call("POST", "/confirmations", kind="suggestions")
    case.call("POST", "/confirmations", kind="defaults")

    draft = case.view()
    if form_id not in BEFORE_RESULT:  # every system added after Lung-RADS answers with `result`
        assert draft["result"]["category"] == sample.category
        assert [n["result"]["category"] for n in draft["nodules"]] == [sample.lesion_category]
    else:
        assert "result" not in draft and "result" not in draft["nodules"][0]
    assert [f for f in draft["fields"].values() if f["status"] == "suggested"] == []
    signed = sign(client, case.id).json()
    assert signed["status"] == "finalized"
    assert case.view() == signed
    assert case.row()["category"] == sample.category
    assert [s["key"] for s in signed["report"]["sections"]] == [
        "diagnosis",
        "technique",
        "description",
        "conclusion",
    ]
    studies = client.get(f"{API}/patients/p-demo-01/reports").json()
    study = next(s for s in studies if s["id"] == case.id)
    assert study["category"] == sample.category and study["conclusion"]
    assert study["form_id"] == form_id


@every_system
def test_a_physician_value_outlives_its_nodule_as_a_reminder(
    client: TestClient, form_id: str
) -> None:
    sample = SAMPLES[form_id]
    case = open_case(client, form_id, sample.nodule_template)
    view = case.dictate(sample.line)
    nodule = view["nodules"][0]
    key, value = sample.nodule_field
    case.call(
        "PUT",
        f"/overrides/nodules.{nodule['id']}.{key}",
        value=value,
        nodule_anchor=nodule["anchor"],
    )

    view = case.call("DELETE", f"/transcript-segments/{view['transcript'][0]['id']}")

    assert view["nodules"] == []
    assert "OVERRIDE_ORPHANED" in [i["code"] for i in view["issues"]]


@every_system
def test_a_case_can_be_filled_by_hand(client: TestClient, form_id: str) -> None:
    sample = SAMPLES[form_id]
    case = open_case(client, form_id, sample.nodule_template)
    nodule = case.call("POST", "/nodules", 201)["nodules"][0]
    key, value = sample.nodule_field
    path = f"nodules.{nodule['id']}.{key}"
    view = case.call("PUT", f"/overrides/{path}", value=value, nodule_anchor=nodule["anchor"])
    assert view["fields"][path]["value"] == value
    assert view["slm"]["state"] == "idle"
