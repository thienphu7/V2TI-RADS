"""Nodule identity over HTTP: a manual edit stays with its nodule when a sentence is deleted."""

API = "/api/v1"
RIGHT = "thùy phải có nhân đặc đồng âm"
LEFT = "thùy trái có một nhân đặc tăng âm"


def create(client) -> str:
    res = client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    assert res.status_code == 201
    return res.json()["id"]


def dictate(client, rid: str, *lines: str) -> dict:
    view: dict = {}
    for line in lines:
        res = client.post(f"{API}/reports/{rid}/transcript-segments", json={"text": line})
        assert res.status_code == 201, res.text
        view = res.json()
    return view


def nodule_at(view: dict, lobe: str) -> dict:
    return next(
        n for n in view["nodules"] if view["fields"][f"nodules.{n['id']}.lobe"]["value"] == lobe
    )


def test_deleting_first_nodule_after_manual_edit_keeps_second_nodule_untouched(client) -> None:
    rid = create(client)
    view = dictate(client, rid, RIGHT, LEFT)
    right = nodule_at(view, "right")
    res = client.put(
        f"{API}/reports/{rid}/overrides/nodules.{right['id']}.echogenicity",
        json={"value": "hypoechoic"},
    )
    assert res.status_code == 200
    view = res.json()
    segment_id = next(s["id"] for s in view["transcript"] if "thùy phải" in s["text"])

    res = client.delete(f"{API}/reports/{rid}/transcript-segments/{segment_id}")

    assert res.status_code == 200
    view = res.json()
    assert len(view["nodules"]) == 1
    left = nodule_at(view, "left")
    field = view["fields"][f"nodules.{left['id']}.echogenicity"]
    assert (field["value"], field["status"], field["overridden"]) == (
        "hyperechoic",
        "suggested",
        False,
    )
    assert left["assessment"]["tr_level"] == "TR3"


def test_added_nodule_gets_a_server_id_that_is_not_reused(client) -> None:
    rid = create(client)
    dictate(client, rid, RIGHT)

    first = client.post(f"{API}/reports/{rid}/nodules")
    assert first.status_code == 201
    first_id = max(n["id"] for n in first.json()["nodules"])
    assert first_id >= 1000
    client.put(f"{API}/reports/{rid}/overrides/nodules.{first_id}._removed", json={"value": True})

    second = client.post(f"{API}/reports/{rid}/nodules").json()

    ids = [n["id"] for n in second["nodules"]]
    assert first_id not in ids
    assert len(ids) == 2
