"""The enabled forms over HTTP, and a report opened with a form that is not enabled."""

import pytest

from tests.helpers import API


def test_the_enabled_forms_are_listed_default_first(client) -> None:
    res = client.get(f"{API}/forms")
    assert res.status_code == 200
    assert res.json() == [
        {
            "id": "tirads-acr-2017",
            "version": "1.0",
            "title": "Siêu âm tuyến giáp",
            "classification": "TI-RADS",
            "standard": {
                "name": "ACR TI-RADS",
                "version": "2017",
                "release": None,
                "reference": "ACR TI-RADS White Paper (Tessler et al., JACR 2017)",
            },
            "modality": "US",
            "default": True,
            "ready": True,
        }
    ]


def test_a_report_names_its_form(client) -> None:
    res = client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    assert res.status_code == 201
    assert (res.json()["form_id"], res.json()["form_version"]) == ("tirads-acr-2017", "1.0")
    rows = client.get(f"{API}/reports").json()
    assert rows[0]["form_id"] == "tirads-acr-2017"


def test_a_form_that_is_not_enabled_is_refused(client) -> None:
    res = client.post(
        f"{API}/reports",
        json={"patient_id": "p-demo-01", "template_id": "nodule", "form_id": "lungrads-2022"},
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "FORM_NOT_ENABLED"


def test_field_definitions_name_their_form_and_default_to_it(client) -> None:
    default = client.get(f"{API}/field-definitions").json()
    assert (default["form_id"], default["form_version"]) == ("tirads-acr-2017", "1.0")
    named = client.get(f"{API}/field-definitions", params={"form": "tirads-acr-2017"}).json()
    assert named == default
    assert [s["id"] for s in named["layout"]["sections"]] == ["gland", "lesion", "other"]


def test_lists_can_be_narrowed_to_a_form(client) -> None:
    client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    rows = client.get(f"{API}/reports", params={"form": "tirads-acr-2017"}).json()
    assert rows and {r["form_id"] for r in rows} == {"tirads-acr-2017"}
    templates = client.get(f"{API}/templates", params={"form": "tirads-acr-2017"}).json()
    assert templates and {t["form_id"] for t in templates} == {"tirads-acr-2017"}


def test_a_form_without_a_system_that_is_not_enabled_has_no_lists(client) -> None:
    for path in ("field-definitions", "templates", "reports"):
        res = client.get(f"{API}/{path}", params={"form": "pirads-2.1"})
        assert res.status_code == 422, path
        assert res.json()["error"]["code"] == "FORM_NOT_ENABLED"


def test_a_report_of_a_version_no_longer_offered_can_still_be_opened(
    make_client, fake_engine
) -> None:
    """ADR 0015: a 2022 case keeps its form while new cases are v2026 ones."""
    patient = {"patient_id": "p-demo-01"}
    old, new = "lungrads-2022", "lungrads-2026"
    with make_client(fake_engine, forms=f"tirads-acr-2017,{old}") as c:
        body = {**patient, "form_id": old, "template_id": "lungrads-nodule"}
        report = c.post(f"{API}/reports", json=body).json()
        defined = c.get(f"{API}/field-definitions", params={"form": old}).json()
        templates = c.get(f"{API}/templates", params={"form": old}).json()

    with make_client(fake_engine, forms=f"tirads-acr-2017,{new}", signed_in=False) as c:
        assert [f["id"] for f in c.get(f"{API}/forms").json()] == ["tirads-acr-2017", new]
        # what the workspace asks for to show the case
        assert c.get(f"{API}/reports/{report['id']}").json()["report"] == report["report"]
        assert c.get(f"{API}/field-definitions", params={"form": old}).json() == defined
        assert c.get(f"{API}/templates", params={"form": old}).json() == templates
        # its template can be changed, and no new case is made with its form
        url = f"{API}/reports/{report['id']}"
        moved = c.patch(url, json={"template_id": "lungrads-normal"})
        assert moved.status_code == 200, moved.text
        refused = c.post(f"{API}/reports", json=body)
        assert refused.json()["error"]["code"] == "FORM_NOT_ENABLED"
        listed = {t["form_id"] for t in c.get(f"{API}/templates").json()}
        assert listed == {"tirads-acr-2017", new}


def test_an_enabled_form_without_a_layout_yet_says_so(
    make_client, fake_engine, monkeypatch
) -> None:
    from app.services.rads import registry

    monkeypatch.delitem(registry.FACTORIES, "lungrads-2022")
    with make_client(fake_engine, forms="tirads-acr-2017,lungrads-2022") as c:
        res = c.get(f"{API}/field-definitions", params={"form": "lungrads-2022"})
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "FORM_NOT_READY"
        ready = {f["id"]: f["ready"] for f in c.get(f"{API}/forms").json()}
        assert ready == {"tirads-acr-2017": True, "lungrads-2022": False}


def test_lung_rads_is_offered_only_where_v2t_forms_lists_it(make_client, fake_engine) -> None:
    with make_client(fake_engine, forms="tirads-acr-2017,lungrads-2022") as c:
        forms = c.get(f"{API}/forms").json()
        assert [(f["id"], f["ready"], f["default"]) for f in forms] == [
            ("tirads-acr-2017", True, True),
            ("lungrads-2022", True, False),
        ]
        c.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
        assert c.get(f"{API}/reports", params={"form": "lungrads-2022"}).json() == []


def test_lung_field_definitions_come_from_the_pack(make_client, fake_engine) -> None:
    with make_client(fake_engine, forms="tirads-acr-2017,lungrads-2022") as c:
        res = c.get(f"{API}/field-definitions", params={"form": "lungrads-2022"})
        assert res.status_code == 200
        body = res.json()
    assert (body["form_id"], body["form_version"]) == ("lungrads-2022", "0.1-draft")
    assert body["rules_version"] == "ACR-LungRADS-v2022"
    assert body["ontology_version"].startswith("0.1-draft+")
    size = body["fields"]["nodule.size"]
    assert size["kind"] == "dims" and size["unit"] == "mm"
    assert size["axes"] == [
        {"key": "long_mm", "label": "Dài"},
        {"key": "short_mm", "label": "Ngắn"},
    ]
    attenuation = body["fields"]["nodule.attenuation"]
    assert [o["value"] for o in attenuation["options"]] == ["solid", "part_solid", "ground_glass"]
    assert attenuation["options"][0]["label"] == "Đặc"
    categories = body["fields"]["impression.category"]["options"]
    assert [o["value"] for o in categories] == ["0", "1", "2", "3", "4A", "4B", "4X"]
    assert [s["id"] for s in body["layout"]["sections"]] == [
        "exam",
        "lungs",
        "lesion",
        "airway_cyst",
        "extrapulmonary",
        "conclusion",
    ]
    assert body["layout"]["score_categories"] == []
    lung = body["lungrads"]
    assert (lung["category_path"], lung["s_path"]) == (
        "impression.category",
        "incidental.significant",
    )
    assert lung["categories"][4] == {
        "code": "4A",
        "label": "Nghi ngờ",
        "management": (
            "CLVT liều thấp sau 3 tháng; có thể cân nhắc PET/CT nếu nốt đặc hoặc thành phần đặc"
            " ≥ 8 mm."
        ),
    }


def test_tirads_field_definitions_carry_no_lung_keys(client) -> None:
    body = client.get(f"{API}/field-definitions").json()
    assert "lungrads" not in body
    assert all("axes" not in f for f in body["fields"].values())


@pytest.mark.parametrize("body", [[1], [], "x", 1, {"form_id": ["lungrads-2022"]}, {}])
def test_a_template_of_another_shape_is_refused(client, body: object) -> None:
    for method, path in (("POST", "/templates"), ("PUT", "/templates/any")):
        res = client.request(method, f"{API}{path}", json=body)
        assert res.status_code == 422, f"{method}: {res.text}"
