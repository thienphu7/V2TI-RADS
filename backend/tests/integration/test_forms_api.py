"""The enabled forms over HTTP, and a report opened with a form that is not enabled."""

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


def test_a_form_that_is_not_enabled_has_no_lists(client) -> None:
    for path in ("field-definitions", "templates", "reports"):
        res = client.get(f"{API}/{path}", params={"form": "lungrads-2022"})
        assert res.status_code == 422, path
        assert res.json()["error"]["code"] == "FORM_NOT_ENABLED"


def test_an_enabled_form_without_a_layout_yet_says_so(make_client, fake_engine) -> None:
    # Lung-RADS can be listed in V2T_FORMS before its fields and layout exist (plan phase F)
    with make_client(fake_engine, forms="tirads-acr-2017,lungrads-2022") as c:
        res = c.get(f"{API}/field-definitions", params={"form": "lungrads-2022"})
        assert res.status_code == 422
        assert res.json()["error"]["code"] == "FORM_NOT_READY"
        c.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
        assert c.get(f"{API}/reports", params={"form": "lungrads-2022"}).json() == []
        assert c.get(f"{API}/templates", params={"form": "lungrads-2022"}).json() == []
        ids = [f["id"] for f in c.get(f"{API}/forms").json()]
        assert ids == ["tirads-acr-2017", "lungrads-2022"]
