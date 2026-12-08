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
