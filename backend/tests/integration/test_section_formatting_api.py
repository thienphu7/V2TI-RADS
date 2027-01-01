"""Formatting of a hand-edited section, over the API: kept, printed, signed and dropped."""

import json
from typing import Any

import pytest

from tests.helpers import API, sign

LINES = [
    {"spans": [{"text": "Nhân giáp ", "marks": ["bold"]}, {"text": "thùy phải"}]},
    {"spans": [{"text": "Theo dõi"}], "list_kind": "number"},
    {"spans": [{"text": "Siêu âm lại"}], "list_kind": "number"},
]
TEXT = "Nhân giáp thùy phải\n1. Theo dõi\n2. Siêu âm lại"


@pytest.fixture
def rid(client) -> str:
    res = client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": "nodule"})
    return res.json()["id"]


def edit(client, rid: str, key: str = "conclusion", **body: Any) -> dict[str, Any]:
    res = client.put(f"{API}/reports/{rid}/section-edits/{key}", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def lines_of(view: dict[str, Any], key: str = "conclusion") -> list[dict[str, Any]]:
    return next(s for s in view["report"]["sections"] if s["key"] == key)["lines"]


def test_the_text_is_taken_from_the_formatted_lines(client, store, rid) -> None:
    view = edit(client, rid, text="something else", lines=LINES)
    lines = lines_of(view)
    assert lines[0]["spans"][0] == {
        "text": "Nhân giáp ",
        "status": "edited",
        "field": None,
        "default_key": None,
        "marks": ["bold"],
    }
    assert [x.get("marker") for x in lines] == [None, "1.", "2."]
    assert store.get_report(rid).state.section_edits == {"conclusion": TEXT}


def test_a_client_that_sends_text_alone_drops_the_formatting(client, store, rid) -> None:
    edit(client, rid, text="", lines=LINES)
    view = edit(client, rid, text=TEXT)
    assert all("marks" not in s for x in lines_of(view) for s in x["spans"])
    assert store.get_report(rid).state.section_formats == {}


def test_lines_without_formatting_are_stored_as_text_alone(client, store, rid) -> None:
    edit(client, rid, text="", lines=[{"spans": [{"text": "Một"}]}, {"spans": [{"text": "Hai"}]}])
    state = store.get_report(rid).state
    assert state.section_edits == {"conclusion": "Một\nHai"}
    assert "section_formats" not in state.model_dump()


def test_restoring_the_section_drops_its_formatting(client, store, rid) -> None:
    edit(client, rid, text="", lines=LINES)
    client.delete(f"{API}/reports/{rid}/section-edits/conclusion")
    edit(client, rid, text=TEXT)
    assert store.get_report(rid).state.section_formats == {}


def test_signing_and_opening_again_keep_the_formatting(client, rid) -> None:
    drafted = lines_of(edit(client, rid, text="", lines=LINES))
    signed = sign(client, rid).json()
    assert signed["status"] == "finalized" and lines_of(signed) == drafted
    studies = client.get(f"{API}/patients/p-demo-01/reports").json()
    assert next(s for s in studies if s["id"] == rid)["conclusion"] == TEXT.split("\n")
    reopened = client.delete(f"{API}/reports/{rid}/finalization").json()
    assert lines_of(reopened) == drafted


def test_the_diagnosis_stays_plain(client, store, rid) -> None:
    view = edit(client, rid, "diagnosis", text="", lines=[LINES[0]])
    assert view["order"]["clinical_diagnosis"] == "Nhân giáp thùy phải"
    assert "marks" not in lines_of(view, "diagnosis")[0]["spans"][0]
    assert store.get_report(rid).state.section_formats == {}


@pytest.mark.parametrize(
    "lines",
    [
        [{"spans": [{"text": "x" * 6000}]}] * 2,
        [{"spans": []}] * 1001,
        [{"spans": [{"text": "a", "marks": ["<b>"]}]}],
        [{"spans": [{"text": "a"}], "html": "<b>a</b>"}],
    ],
)
def test_too_much_or_unknown_formatting_is_refused(client, rid, lines) -> None:
    res = client.put(
        f"{API}/reports/{rid}/section-edits/conclusion", json={"text": "", "lines": lines}
    )
    assert res.status_code == 422


def test_a_case_without_formatting_has_no_new_keys(client, store, rid) -> None:
    view = edit(client, rid, text="Kết luận riêng.")
    stored = store.get_report(rid).model_dump_json()
    for key in ('"marks"', '"marker"', '"list_kind"', '"section_formats"'):
        assert key not in json.dumps(view) and key not in stored
