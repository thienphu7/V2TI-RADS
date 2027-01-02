"""Formatting of templates, for every system whose templates physicians can make."""

from collections.abc import Iterator
from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.adapters.storage import migrations
from app.adapters.storage.sql import SqlStore
from app.core.config import Settings
from app.main import create_app
from app.services.rads import registry

API = "/api/v1"
# form: a built-in template, the key of a block's heading, a heading, what its line has before it
SYSTEMS = {
    "tirads-acr-2017": ("nodule", "title", "Thùy phải", "- "),
    "lungrads-2022": ("lungrads-nodule", "label", "Màng phổi", ""),
    "lungrads-2026": ("lungrads-2026-nodule", "label", "Màng phổi", ""),
    "birads-mg-2025": ("birads-mg-lesion", "title", "Vú phải", "- "),
    "birads-us-2025": ("birads-us-lesion", "title", "Vú phải", "- "),
    "lirads-ctmr-2018": ("lirads-lesion", "title", "Gan", "- "),
    "orads-us-2022": ("orads-lesion", "title", "Tử cung", "- "),
    "pirads-2-1": ("pirads-lesion", "title", "Túi tinh", "- "),
}
TECHNIQUE = [{"spans": [{"text": "Chụp "}, {"text": "liều thấp", "marks": ["bold"]}]}]
NOTE = [
    {"spans": [{"text": "Đã hội chẩn", "marks": ["italic"]}]},
    {"spans": [{"text": "một"}], "list_kind": "number"},
    {"spans": [{"text": "hai"}], "list_kind": "number"},
]


@pytest.fixture
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        auth_required=False,
        seed_demo=True,
        asr_preload=False,
        ui_dir="__none__",
        slm_backend="off",
        forms=",".join(SYSTEMS),
    )
    store = SqlStore.from_url("sqlite://")
    migrations.upgrade(store.engine)
    with TestClient(create_app(settings=settings, store=store)) as c:
        yield c


def template(client: TestClient, form_id: str, **changes: Any) -> dict[str, Any]:
    """A formatted copy of the form's nodule template, as the editor sends it."""
    source_id, heading, named, _ = SYSTEMS[form_id]
    listed = client.get(f"{API}/templates", params={"form": form_id}).json()
    source = next(t for t in listed if t["id"] == source_id)
    blocks = [
        {**b, "heading_marks": ["underline", "bold"]} if b[heading] == named else b
        for b in source["blocks"]
    ]
    note = {"type": "custom", heading: "Ghi chú", "text": "cũ", "text_format": NOTE}
    body = {
        "name": "Mẫu của khoa",
        "kind": "custom",
        "form_id": form_id,
        "technique": "cũ",
        "technique_format": TECHNIQUE,
        "blocks": [note, *blocks],
        "phrases": {},
    }
    return {**body, **changes}


def saved(client: TestClient, body: dict[str, Any]) -> dict[str, Any]:
    res = client.post(f"{API}/templates", json=body)
    assert res.status_code == 201, res.text
    return dict(res.json())


def report(client: TestClient, form_id: str, template_id: str) -> dict[str, Any]:
    body = {"patient_id": "p-demo-01", "template_id": template_id, "form_id": form_id}
    res = client.post(f"{API}/reports", json=body)
    assert res.status_code == 201, res.text
    return dict(res.json())


def section(view: dict[str, Any], key: str) -> dict[str, Any]:
    return next(s for s in view["report"]["sections"] if s["key"] == key)


def spans(line: dict[str, Any]) -> list[tuple[str, tuple[str, ...]]]:
    return [(s["text"], tuple(s.get("marks", ()))) for s in line["spans"]]


def test_every_system_with_own_templates_is_tested() -> None:
    assert set(SYSTEMS) == set(registry.FACTORIES)


every_system = pytest.mark.parametrize("form_id", SYSTEMS)


@every_system
def test_a_report_prints_the_formatting_and_stays_automatic(
    client: TestClient, form_id: str
) -> None:
    _, _, named, before = SYSTEMS[form_id]
    tpl = saved(client, template(client, form_id))
    # the plain text is made from the formatting, so every other reader sees the same words
    assert tpl["technique"] == "Chụp liều thấp"
    assert tpl["blocks"][0]["text"] == "Đã hội chẩn\n1. một\n2. hai"
    view = report(client, form_id, tpl["id"])
    technique, description = section(view, "technique"), section(view, "description")
    assert spans(technique["lines"][0]) == [("Chụp ", ()), ("liều thấp", ("bold",))]
    assert not technique["edited"] and not description["edited"]
    lines = description["lines"]
    note = next(i for i, x in enumerate(lines) if ("Đã hội chẩn", ("italic",)) in spans(x))
    assert [x.get("marker") for x in lines[note : note + 3]] == [None, "1.", "2."]
    headed = next(x for x in lines if (f"{named}:", ("bold", "underline")) in spans(x))
    assert "".join(s["text"] for s in headed["spans"]).startswith(f"{before}{named}:")


@every_system
def test_formatting_changes_no_word(client: TestClient, form_id: str) -> None:
    """The same template without its formatting prints the same text."""
    marked = template(client, form_id)
    note = [{"spans": [{"text": "Đã hội chẩn"}]}, {"spans": [{"text": "một", "marks": ["bold"]}]}]
    marked["blocks"][0]["text_format"] = note  # lists write their own markers
    plain = {**marked, "technique": "Chụp liều thấp", "technique_format": []}
    plain["blocks"] = [
        {k: v for k, v in b.items() if k not in ("heading_marks", "text_format")}
        for b in marked["blocks"]
    ]
    plain["blocks"][0]["text"] = "Đã hội chẩn\nmột"
    docs = []
    for body in (marked, plain):
        view = report(client, form_id, saved(client, body)["id"])
        docs.append(
            [
                (s["key"], x["indent"], "".join(sp["text"] for sp in x["spans"]))
                for s in view["report"]["sections"]
                for x in s["lines"]
            ]
        )
    assert docs[0] == docs[1]


@every_system
def test_a_template_without_formatting_has_no_new_key(client: TestClient, form_id: str) -> None:
    body = template(client, form_id, technique="Kỹ thuật", technique_format=[])
    for block in body["blocks"]:
        block.pop("heading_marks", None)
        block.pop("text_format", None)
    tpl = saved(client, body)
    assert "technique_format" not in tpl
    assert all(not {"heading_marks", "text_format"} & set(b) for b in tpl["blocks"])
    # formatting that sets nothing is none
    unset = [{"spans": [{"text": "Kỹ thuật"}]}]
    assert "technique_format" not in saved(client, {**body, "technique_format": unset})


@every_system
def test_a_signed_report_keeps_the_formatting_it_was_signed_with(
    client: TestClient, form_id: str
) -> None:
    tpl = saved(client, template(client, form_id))
    view = report(client, form_id, tpl["id"])
    url = f"{API}/reports/{view['id']}"
    signed = client.post(f"{url}/finalization", headers={"If-Match": f'"{view["version"]}"'})
    assert signed.status_code == 200, signed.text
    assert client.delete(f"{API}/templates/{tpl['id']}").status_code == 204
    assert client.get(url).json()["report"] == signed.json()["report"]
    assert spans(section(client.get(url).json(), "technique")["lines"][0])[1][1] == ("bold",)


@every_system
@pytest.mark.parametrize(
    "bad",
    [
        {"spans": [{"text": "x", "marks": ["red"]}]},
        {"spans": [{"text": "x"}], "indent": 9},
        {"spans": [{"text": "x"}], "html": "<b>"},
    ],
)
def test_other_formatting_is_refused(client: TestClient, form_id: str, bad: dict[str, Any]) -> None:
    body = template(client, form_id, technique_format=[bad])
    assert client.post(f"{API}/templates", json=body).status_code == 422
