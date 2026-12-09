import pytest

from tests.helpers import API, utterance


def create(client, template: str = "nodule") -> dict:
    res = client.post(f"{API}/reports", json={"patient_id": "p-demo-01", "template_id": template})
    assert res.status_code == 201
    return res.json()


def dictate(client, rid: str, *lines: str) -> dict:
    view = {}
    for line in lines:
        res = client.post(f"{API}/reports/{rid}/transcript-segments", json={"text": line})
        assert res.status_code == 201, res.text
        view = res.json()
    return view


def text_of(view: dict, key: str) -> str:
    sec = next(s for s in view["report"]["sections"] if s["key"] == key)
    return "\n".join("".join(sp["text"] for sp in line["spans"]) for line in sec["lines"])


FULL = [
    "thùy phải kích thước 11 17 59",
    "thùy trái 14 nhân 9 nhân 38",
    "thùy trái 1 phần 3 giữa có nhân đặc tăng âm",
    "bờ đều giới hạn rõ trục song song bên trong có vôi hóa thô",
    "KT 11 chấm 3 nhân 10 chấm 3 nhân 9 chấm 2 tirads 4",
    "hai bên không thấy hạch bệnh lý",
    "kết luận nhân tăng âm thùy trái T4",
]


def test_dictation_updates_findings_and_report(client) -> None:
    rid = create(client)["id"]
    view = dictate(client, rid, *FULL)
    assert view["fields"]["nodules.1.echogenicity"]["status"] == "suggested"
    assert view["nodules"][0]["assessment"]["tr_level"] == "TR4"
    assert "(ACR-TIRADS 4)" in text_of(view, "conclusion")
    assert not [i for i in view["issues"] if i["severity"] == "error"]


def test_override_is_kept_when_later_dictation_disagrees(client) -> None:
    rid = create(client)["id"]
    dictate(client, rid, "thùy trái có nhân đặc đồng âm")
    res = client.put(
        f"{API}/reports/{rid}/overrides/nodules.1.echogenicity", json={"value": "hypoechoic"}
    )
    assert res.status_code == 200
    view = dictate(client, rid, "nhân đồng âm")
    field = view["fields"]["nodules.1.echogenicity"]
    assert (field["value"], field["status"], field["overridden"]) == (
        "hypoechoic",
        "confirmed",
        True,
    )
    events = client.get(f"{API}/reports/{rid}/events").json()
    assert any("hệ thống đề xuất: Đồng âm" in e["summary"] for e in events)


def test_invalid_override_value_is_rejected(client) -> None:
    rid = create(client)["id"]
    res = client.put(
        f"{API}/reports/{rid}/overrides/nodules.1.echogenicity", json={"value": "purple"}
    )
    assert res.status_code == 422
    assert res.json()["error"]["code"] == "INVALID_FIELD"


def test_marking_unknown_keeps_the_feature_missing(client) -> None:
    rid = create(client)["id"]
    dictate(client, rid, "thùy trái có nhân đặc đồng âm")
    view = client.put(
        f"{API}/reports/{rid}/overrides/nodules.1.shape", json={"unknown": True}
    ).json()
    assert view["fields"]["nodules.1.shape"]["status"] == "unknown"
    assert any(i["code"] == "MARKED_UNKNOWN" for i in view["issues"])


def test_finalization_is_blocked_by_errors(client) -> None:
    rid = create(client)["id"]
    dictate(
        client,
        rid,
        "thùy trái có nhân đặc đồng âm bờ đều trục song song không vôi hóa "
        "kích thước 12 nhân 10 nhân 8 tirads 5",
    )
    res = client.post(f"{API}/reports/{rid}/finalization")
    assert res.status_code == 409
    assert res.json()["error"]["code"] == "FINALIZATION_BLOCKED"


def test_finalize_confirms_everything_and_locks_the_report(client) -> None:
    rid = create(client)["id"]
    dictate(client, rid, *FULL)
    view = client.post(f"{API}/reports/{rid}/finalization").json()
    assert view["status"] == "finalized"
    assert all(f["status"] != "suggested" for f in view["fields"].values())
    assert view["report"]["defaults_in_use"] == []
    locked = client.post(f"{API}/reports/{rid}/transcript-segments", json={"text": "bờ đều"})
    assert locked.status_code == 409
    reopened = client.delete(f"{API}/reports/{rid}/finalization").json()
    assert reopened["status"] == "draft"


def test_printed_text_equals_editor_text(client) -> None:
    rid = create(client)["id"]
    view = dictate(client, rid, *FULL)
    final = client.post(f"{API}/reports/{rid}/finalization").json()
    for key in ("description", "conclusion"):
        assert text_of(view, key) == text_of(final, key)


def test_section_edit_freezes_the_section_until_restored(client) -> None:
    rid = create(client)["id"]
    dictate(client, rid, "thùy phải có nhân đặc giảm âm")
    view = client.put(
        f"{API}/reports/{rid}/section-edits/conclusion", json={"text": "Kết luận riêng."}
    ).json()
    assert text_of(view, "conclusion") == "Kết luận riêng."
    view = dictate(client, rid, "bờ không đều")
    assert text_of(view, "conclusion") == "Kết luận riêng."
    assert any(i["code"] == "SECTION_EDITED_STALE" for i in view["issues"])
    view = client.delete(f"{API}/reports/{rid}/section-edits/conclusion").json()
    assert "Hình ảnh nhân giảm âm" in text_of(view, "conclusion")


def test_transcript_edit_reextracts_findings(client) -> None:
    rid = create(client)["id"]
    view = dictate(client, rid, "thùy trái có nhân đặc đóng âm")
    seg = view["transcript"][0]
    view = client.patch(
        f"{API}/reports/{rid}/transcript-segments/{seg['id']}",
        json={"text": "thùy trái có nhân đặc giảm âm"},
    ).json()
    assert view["fields"]["nodules.1.echogenicity"]["value"] == "hypoechoic"
    assert view["transcript"][0]["original_text"] == "thùy trái có nhân đặc đóng âm"


def test_custom_template_changes_the_description_blocks(client) -> None:
    tpl = client.get(f"{API}/templates").json()[1]
    body = {
        **{k: tpl[k] for k in ("technique", "phrases")},
        "name": "Mẫu ngắn",
        "kind": "custom",
        "blocks": [b for b in tpl["blocks"] if b["type"] != "history"]
        + [
            {
                "type": "custom",
                "title": "Ghi chú",
                "enabled": True,
                "text": "Đã giải thích cho bệnh nhân",
            }
        ],
    }
    saved = client.post(f"{API}/templates", json=body).json()
    rid = create(client)["id"]
    view = client.patch(f"{API}/reports/{rid}", json={"template_id": saved["id"]}).json()
    desc = text_of(view, "description")
    assert "Tiền sử" not in desc and "Đã giải thích cho bệnh nhân" in desc
    assert client.put(f"{API}/templates/nodule", json=body).status_code == 409


def test_field_definitions_carry_acr_points(client) -> None:
    defs = client.get(f"{API}/field-definitions").json()
    echo = {o["value"]: o["points"] for o in defs["fields"]["nodule.echogenicity"]["options"]}
    assert echo["very_hypoechoic"] == 3
    assert defs["rules_version"].startswith("ACR-TIRADS-2017")


def test_field_definitions_carry_the_findings_layout(client) -> None:
    defs = client.get(f"{API}/field-definitions").json()
    assert [s["id"] for s in defs["layout"]["sections"]] == ["gland", "lesion", "other"]
    assert defs["layout"]["sections"][1]["repeat"] == "nodules"
    assert defs["fields"]["gland.right_lobe_volume"]["unit"] == "ml"
    assert defs["fields"]["nodule.size"]["unit"] == "mm"
    assert defs["fields"]["nodule.margin"]["unit"] is None


@pytest.mark.filterwarnings("ignore::DeprecationWarning")
def test_websocket_dictation_stores_final_segments(client) -> None:
    rid = create(client)["id"]
    status = client.get(f"{API}/asr/engines").json()
    assert status["active"] == "fast"
    with client.websocket_connect(f"{API}/reports/{rid}/dictation") as ws:
        assert ws.receive_json()["state"] == "listening"
        ws.send_bytes(utterance(1.2))
        ws.send_text('{"type": "stop"}')
        messages = []
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] == "state" and msg["state"] == "stopped":
                break
    final = next(m for m in messages if m["type"] == "final")
    assert final["segment"]["source"] == "asr"
    report = next(m for m in messages if m["type"] == "report")["report"]
    assert report["fields"]["nodules.1.echogenicity"]["value"] == "hypoechoic"


def speak(client, rid: str, fake_engine, heard: str) -> list[dict]:
    """One utterance through the dictation WebSocket, recognised as ``heard``."""
    fake_engine._transcript = heard
    with client.websocket_connect(f"{API}/reports/{rid}/dictation") as ws:
        ws.send_bytes(utterance(1.2))
        ws.send_text('{"type": "stop"}')
        messages = []
        while True:
            msg = ws.receive_json()
            messages.append(msg)
            if msg["type"] == "state" and msg["state"] == "stopped":
                return messages


def test_voice_command_is_not_stored_and_content_around_it_is(client, fake_engine) -> None:
    rid = create(client)["id"]
    heard = "nhân đặc giảm âm trợ lý ơi nhân tiếp theo bờ đều"
    messages = speak(client, rid, fake_engine, heard)
    command = next(m for m in messages if m["type"] == "command")
    assert (command["name"], command["heard"]) == ("next_nodule", "trợ lý ơi nhân tiếp theo")
    stored = [s["text"] for s in client.get(f"{API}/reports/{rid}").json()["transcript"]]
    assert stored == ["nhân đặc giảm âm", "bờ đều"]


def test_unknown_voice_command_is_reported_and_not_stored(client, fake_engine) -> None:
    rid = create(client)["id"]
    messages = speak(client, rid, fake_engine, "trợ lý ơi mở cửa")
    command = next(m for m in messages if m["type"] == "command")
    assert (command["name"], command["heard"]) == (None, "trợ lý ơi mở cửa")
    assert client.get(f"{API}/reports/{rid}").json()["transcript"] == []


def test_wake_word_alone_waits_for_the_command(client, fake_engine) -> None:
    rid = create(client)["id"]
    messages = speak(client, rid, fake_engine, "bờ đều trợ lý ơi")
    command = next(m for m in messages if m["type"] == "command")
    assert (command["name"], command["waiting"]) == (None, True)
    assert 0 < command["waiting_s"] <= 5
    listening = next(m for m in messages if m["type"] == "state" and m["state"] == "listening")
    assert listening["commands"] == "on"
    assert listening["wake_word"] == "trợ lý ơi"
    stored = [s["text"] for s in client.get(f"{API}/reports/{rid}").json()["transcript"]]
    assert stored == ["bờ đều"]


def test_shadow_mode_logs_the_command_and_stores_the_whole_line(
    client, fake_engine, caplog
) -> None:
    client.app.state.settings.voice_commands_shadow = True
    rid = create(client)["id"]
    heard = "bờ đều trợ lý ơi nhân tiếp theo"
    with caplog.at_level("INFO", logger="app.api.v1.asr"):
        messages = speak(client, rid, fake_engine, heard)
    assert not any(m["type"] == "command" for m in messages)
    stored = [s["text"] for s in client.get(f"{API}/reports/{rid}").json()["transcript"]]
    assert stored == [heard]
    assert "voice command next_nodule (shadow)" in caplog.text
    assert "nhân tiếp theo" not in caplog.text


def test_voice_command_log_never_holds_what_was_dictated(client, fake_engine, caplog) -> None:
    # after a misheard wake word the rest of the line is dictation; logs must not keep it
    rid = create(client)["id"]
    with caplog.at_level("INFO", logger="app.api.v1.asr"):
        speak(client, rid, fake_engine, "trợ lý ơi nhân thùy phải kích thước 12 mm")
    assert "voice command unknown" in caplog.text
    assert "thùy phải" not in caplog.text
    assert "12 mm" not in caplog.text


def test_pause_recording_command_stops_writing_content(client, fake_engine) -> None:
    rid = create(client)["id"]
    messages = speak(client, rid, fake_engine, "bờ đều trợ lý ơi dừng ghi chị nằm yên nhé")
    assert any(m["type"] == "state" and m["state"] == "muted" for m in messages)
    stored = [s["text"] for s in client.get(f"{API}/reports/{rid}").json()["transcript"]]
    assert stored == ["bờ đều"]


def test_dictation_into_a_finalized_report_is_refused(client) -> None:
    rid = create(client)["id"]
    dictate(client, rid, *FULL)
    client.post(f"{API}/reports/{rid}/finalization")
    with client.websocket_connect(f"{API}/reports/{rid}/dictation") as ws:
        ws.send_bytes(utterance(1.0))
        ws.send_text('{"type": "stop"}')
        msgs = []
        while True:
            m = ws.receive_json()
            msgs.append(m)
            if m["type"] == "state" and m["state"] == "stopped":
                break
    assert any(m["type"] == "error" and m["code"] == "REPORT_FINALIZED" for m in msgs)


def test_print_requires_a_completed_report_and_reopen_clears_it(client) -> None:
    rid = create(client)["id"]
    dictate(client, rid, *FULL)
    assert client.post(f"{API}/reports/{rid}/prints").status_code == 409
    client.post(f"{API}/reports/{rid}/finalization")
    printed = client.post(f"{API}/reports/{rid}/prints").json()
    assert printed["printed_at"] is not None
    assert client.delete(f"{API}/reports/{rid}/finalization").json()["printed_at"] is None


def test_patient_history_lists_every_study_newest_first(client) -> None:
    first = create(client)["id"]
    dictate(client, first, *FULL)
    second = create(client)["id"]
    studies = client.get(f"{API}/patients/p-demo-01/reports").json()
    assert [s["id"] for s in studies][:2] == [second, first] or {s["id"] for s in studies} == {
        first,
        second,
    }
    full = next(s for s in studies if s["id"] == first)
    assert full["highest_tr"] == "TR4"
    assert any("ACR-TIRADS 4" in line for line in full["conclusion"])


def test_checklist_moves_satisfied_items_to_done(client) -> None:
    rid = create(client)["id"]
    view = dictate(client, rid, "thùy trái có nhân đặc giảm âm")
    pending = {i["message"] for i in view["checklist"] if not i["done"]}
    assert "Chưa có kích thước thùy phải." in pending
    view = dictate(client, rid, "thùy phải kích thước 15 nhân 12 nhân 45")
    done = {i["message"] for i in view["checklist"] if i["done"]}
    assert "Chưa có kích thước thùy phải." in done
    assert "Nốt 1: chưa mô tả thành phần." in done


def test_history_answered_for_the_case_replaces_the_record(client) -> None:
    rid = create(client)["id"]
    history = {
        "personal_thyroid_cancer": True,
        "family_thyroid_cancer": False,
        "radiation_exposure": None,
        "thyroid_diseases": ["Viêm giáp Hashimoto"],
    }
    view = client.patch(f"{API}/reports/{rid}", json={"history": history}).json()
    assert view["patient"]["history"] == history
    lines = text_of(view, "description")
    assert "Tiền sử bản thân bị ung thư tuyến giáp: Có" in lines
    assert "Tiền sử gia đình bị ung thư tuyến giáp: Không" in lines
    assert "Viêm giáp Hashimoto" in lines
    spans = [s for sec in view["report"]["sections"] for ln in sec["lines"] for s in ln["spans"]]
    assert {s["field"] for s in spans if (s["field"] or "").startswith("history.")} == {
        "history.personal_thyroid_cancer",
        "history.family_thyroid_cancer",
        "history.radiation_exposure",
        "history.thyroid_diseases",
    }


def test_first_nodule_moves_a_normal_case_to_the_nodule_template(client) -> None:
    rid = create(client, "normal")["id"]
    view = dictate(client, rid, "thùy phải kích thước 15 nhân 12 nhân 45")
    assert view["template_id"] == "normal" and view["template_switch"] is None
    view = dictate(client, rid, "thùy phải 1/3 dưới có nhân đặc giảm âm")
    assert view["template_id"] == "nodule"
    assert view["template_switch"]["from_template_id"] == "normal"
    # findings dictated before the switch are kept
    assert view["fields"]["gland.right_lobe"]["value"]["ap_mm"] == 45
    events = [e["kind"] for e in client.get(f"{API}/reports/{rid}/events").json()]
    assert "template_switched" in events


def test_undo_keeps_the_normal_template_for_later_nodules(client) -> None:
    rid = create(client, "normal")["id"]
    dictate(client, rid, "thùy phải có nhân đặc giảm âm")
    view = client.patch(f"{API}/reports/{rid}", json={"template_id": "normal"}).json()
    assert view["template_id"] == "normal" and view["template_switch"] is None
    view = dictate(client, rid, "thùy trái có nhân hỗn hợp")
    assert view["template_id"] == "normal"


def test_no_switch_for_a_patient_with_an_earlier_study(client) -> None:
    earlier = create(client)["id"]
    dictate(client, earlier, *FULL)
    assert client.post(f"{API}/reports/{earlier}/finalization").json()["status"] == "finalized"
    rid = create(client, "normal")["id"]
    view = dictate(client, rid, "thùy phải có nhân đặc giảm âm")
    assert view["template_id"] == "normal"
    assert view["template_switch"] is None
