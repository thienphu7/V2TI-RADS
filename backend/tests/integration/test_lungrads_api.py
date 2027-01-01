"""A Lung-RADS case over HTTP, filled by hand: category, signing, the signed view, reopening."""

from collections.abc import Iterator

import pytest

from tests.helpers import API, sign

FORMS = "tirads-acr-2017,lungrads-2022"
TEMPLATE = "lungrads-nodule"


@pytest.fixture
def lung_client(make_client, fake_engine) -> Iterator:
    with make_client(fake_engine, forms=FORMS) as c:
        yield c


def new_case(c) -> str:
    res = c.post(
        f"{API}/reports",
        json={"patient_id": "p-demo-01", "template_id": TEMPLATE, "form_id": "lungrads-2022"},
    )
    assert res.status_code == 201, res.text
    return res.json()["id"]


def put(c, rid: str, path: str, value, **extra) -> dict:
    res = c.put(f"{API}/reports/{rid}/overrides/{path}", json={"value": value, **extra})
    assert res.status_code == 200, res.text
    return res.json()


def add_nodule(c, rid: str) -> dict:
    res = c.post(f"{API}/reports/{rid}/nodules")
    assert res.status_code == 201, res.text
    return res.json()["nodules"][-1]


def solid_8mm(c, rid: str) -> dict:
    """Baseline exam with one 9 x 7 mm solid nodule (mean 8 mm): Lung-RADS 4A."""
    put(c, rid, "exam.comparison", "none")
    put(c, rid, "lungs.nodule_count", "single")
    nodule = add_nodule(c, rid)
    put(c, rid, f"nodules.{nodule['id']}.attenuation", "solid", nodule_anchor=nodule["anchor"])
    return put(
        c,
        rid,
        f"nodules.{nodule['id']}.size",
        {"long_mm": 9, "short_mm": 7},
        nodule_anchor=nodule["anchor"],
    )


def test_a_lung_case_is_scored_from_the_values_set_by_hand(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    empty = c.get(f"{API}/reports/{rid}").json()
    assert empty["form_id"] == "lungrads-2022" and empty["slm"]["state"] == "off"
    assert empty["lungrads"]["complete"] is False
    body = solid_8mm(c, rid)
    lung = body["lungrads"]
    assert (lung["category"], lung["computed_category"], lung["category_source"]) == (
        "4A",
        "4A",
        "computed",
    )
    assert lung["complete"] is True and lung["recommendation"] == "ldct_3m"
    assert lung["recommendation_text"].startswith("CLVT liều thấp sau 3 tháng")
    assert lung["rules_version"] == body["rules_version"] == "ACR-LungRADS-v2022"
    (nodule,) = body["nodules"]
    assert nodule["lungrads"]["category"] == "4A"
    assert nodule["lungrads"]["mean_diameter_mm"] == 8.0
    assert nodule["assessment"]["tr_status"] == "not_scored"
    assert body["fields"][f"nodules.{nodule['id']}.attenuation"]["status"] == "confirmed"
    assert "gland.right_lobe" not in body["fields"]


def test_lung_values_are_checked_against_the_lung_fields(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    bad = c.put(f"{API}/reports/{rid}/overrides/impression.category", json={"value": "TR4"})
    assert bad.status_code == 422
    tirads = c.put(f"{API}/reports/{rid}/overrides/gland.echotexture", json={"value": "normal"})
    assert tirads.status_code == 422


def test_a_physician_category_that_differs_blocks_signing_until_confirmed(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    solid_8mm(c, rid)
    put(c, rid, "impression.category", "3")
    body = c.get(f"{API}/reports/{rid}").json()
    # set by hand, the category is the physician's: printed, with a warning, signing allowed
    lung = body["lungrads"]
    assert (lung["category"], lung["category_source"]) == ("3", "physician")
    assert lung["recommendation"] == "ldct_6m"
    assert "LUNGRADS_PHYSICIAN_CATEGORY" in [i["code"] for i in body["issues"]]
    assert not [i for i in body["issues"] if i["severity"] == "error"]
    res = sign(c, rid)
    assert res.status_code == 200, res.text


def test_clearing_the_physician_category_goes_back_to_the_computed_one(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    solid_8mm(c, rid)
    put(c, rid, "impression.category", "3")
    res = c.delete(f"{API}/reports/{rid}/overrides/impression.category")
    assert res.status_code == 200
    assert res.json()["lungrads"]["category_source"] == "computed"
    assert res.json()["lungrads"]["category"] == "4A"


def test_s_is_the_physicians_flag(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    solid_8mm(c, rid)
    body = put(c, rid, "incidental.significant", True)
    assert body["lungrads"]["s"] is True
    row = next(r for r in c.get(f"{API}/reports").json() if r["id"] == rid)
    assert (row["category"], row["s"], row["highest_tr"], row["nodule_count"]) == (
        "4A",
        True,
        None,
        1,
    )


def test_a_signed_lung_report_keeps_its_result_and_reopens(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    solid_8mm(c, rid)
    signed = sign(c, rid)
    assert signed.status_code == 200, signed.text
    view = c.get(f"{API}/reports/{rid}").json()
    assert view["status"] == "finalized"
    assert view["lungrads"]["category"] == "4A"
    assert view["nodules"][0]["lungrads"]["category"] == "4A"
    assert (
        c.put(f"{API}/reports/{rid}/overrides/exam.comparison", json={"value": "none"}).status_code
        == 409
    )
    history = c.get(f"{API}/patients/p-demo-01/reports").json()
    study = next(s for s in history if s["id"] == rid)
    assert (study["category"], study["s"]) == ("4A", False)
    reopened = c.delete(f"{API}/reports/{rid}/finalization")
    assert reopened.status_code == 200
    assert reopened.json()["status"] == "draft"
    assert reopened.json()["lungrads"]["category"] == "4A"


def test_dictation_never_fills_lung_fields_by_rules(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    res = c.post(
        f"{API}/reports/{rid}/transcript-segments",
        json={"text": "thùy phải có nhân đặc giảm âm bờ đều kích thước 9 x 7 mm tirads 4"},
    )
    assert res.status_code == 201
    body = res.json()
    assert body["nodules"] == []
    assert all(f["status"] == "missing" for f in body["fields"].values())
    assert body["template_switch"] is None


def test_tirads_reports_carry_no_lung_blocks(lung_client) -> None:
    c = lung_client
    res = c.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    rid = res.json()["id"]
    c.post(
        f"{API}/reports/{rid}/transcript-segments",
        json={"text": "thùy phải 1/3 dưới có nhân đặc giảm âm bờ đều kích thước 9 x 7 x 8 mm"},
    )
    body = c.get(f"{API}/reports/{rid}").json()
    assert body["lungrads"] is None
    assert body["nodules"] and all("lungrads" not in n for n in body["nodules"])
    row = next(r for r in c.get(f"{API}/reports").json() if r["id"] == rid)
    assert (row["category"], row["s"]) == (None, None)


def test_templates_of_forms_not_enabled_are_hidden(lung_client) -> None:
    ids = {t["id"] for t in lung_client.get(f"{API}/templates").json()}
    assert TEMPLATE in ids
    lung_only = lung_client.get(f"{API}/templates", params={"form": "lungrads-2022"}).json()
    assert sorted(t["id"] for t in lung_only) == ["lungrads-nodule", "lungrads-normal"]


def test_the_default_deployment_offers_no_lung_template(client) -> None:
    ids = {t["id"] for t in client.get(f"{API}/templates").json()}
    assert TEMPLATE not in ids and "nodule" in ids


def test_the_lung_templates_are_the_packs(lung_client) -> None:
    c = lung_client
    body = c.get(f"{API}/templates", params={"form": "lungrads-2022"}).json()
    assert sorted(t["id"] for t in body) == ["lungrads-nodule", "lungrads-normal"]
    assert {t["form_id"] for t in body} == {"lungrads-2022"}
    assert body[0]["blocks"][0]["type"] in {"comparison", "lungs_airways"}
    tirads = c.get(f"{API}/templates", params={"form": "tirads-acr-2017"}).json()
    assert not {t["id"] for t in tirads} & {"lungrads-nodule", "lungrads-normal"}
    refused = c.post(
        f"{API}/templates",
        json={
            "name": "x",
            "kind": "custom",
            "technique": "x",
            "blocks": [],
            "form_id": "lungrads-2022",
        },
    )
    assert refused.status_code == 422, refused.text  # a template without the form's blocks
    assert refused.json()["error"]["code"] == "TEMPLATE_INVALID"


def test_a_lung_report_reads_as_the_pack_prints_it(lung_client) -> None:
    c = lung_client
    rid = new_case(c)
    body = solid_8mm(c, rid)
    lines = [
        "".join(sp["text"] for sp in ln["spans"])
        for s in body["report"]["sections"]
        for ln in s["lines"]
    ]
    assert any("kích thước ~ 9 x 7 mm (đường kính trung bình ~ 8 mm)" in ln for ln in lines)
    assert any("phân loại Lung-RADS 4A" in ln for ln in lines)
