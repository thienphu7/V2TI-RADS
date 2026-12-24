"""The Lung-RADS LLM contract: prompt and schema from the pack, answer -> suggestions."""

import json
from pathlib import Path

import jsonschema
import pytest

from app.domain.lungrads.extraction import AnswerSegment, lung_extraction_result
from app.forms.extraction import NOT_ASKED, asked_fields, form_extraction_request
from app.schemas.lungrads import LungExtraction
from app.services.rads.lungrads import LungRadsSystem

FORMS = Path("data/forms")
SHOTS = FORMS / "lungrads-2022" / "prompts" / "extraction" / "v1" / "few_shots.jsonl"


@pytest.fixture(scope="module")
def lung() -> LungRadsSystem:
    return LungRadsSystem.load(FORMS)


def read(lung: LungRadsSystem, answer: dict, *texts: str):
    segments = [AnswerSegment(id=f"s{i}", text=t, at=None) for i, t in enumerate(texts, 1)]
    parsed = LungExtraction.model_validate(answer)
    return lung_extraction_result(parsed, segments, lung.registry, lung.label, "fake", "abc123")


def test_the_prompt_and_schema_name_every_field_and_the_inference_hints(lung) -> None:
    request = lung.reader().request
    assert request.schema["$id"] == "voice2rads/lungrads_extraction/0.1"
    assert request.version.startswith("lungrads-2022-onto0.1-draft-v2-")
    exam, nodule = asked_fields(lung.ontology)
    assert set(request.schema["properties"]["fields"]["properties"]) == set(exam)
    item = request.schema["properties"]["nodules"]["items"]
    assert set(item["properties"]["fields"]["properties"]) == set(nodule)
    for key in [*exam, *nodule]:
        assert f"- {key} (" in request.system
    assert not NOT_ASKED & set(exam)
    # I01 / I03 reach the model as hints (owner decision 9)
    assert "- I01: " in request.system and "- I03: " in request.system
    assert "{{" not in request.system


def test_the_few_shot_answers_fit_the_schema_and_the_model(lung) -> None:
    schema = lung.reader().request.schema
    for line in SHOTS.read_text(encoding="utf-8").splitlines():
        gold = json.loads(line)["gold"]
        jsonschema.validate(gold, schema)
        LungExtraction.model_validate(gold)


def test_an_answer_becomes_llm_suggestions_with_quotes_and_segment_anchors(lung) -> None:
    gold = json.loads(SHOTS.read_text(encoding="utf-8").splitlines()[0])["gold"]
    result = read(
        lung,
        gold,
        "không có phim cũ để so sánh",
        "thùy trên phổi phải có một nốt đặc bờ đều kích thước chín nhân bảy mi li mét",
        "không thấy bất thường khoang màng phổi hai bên. vôi hóa động mạch vành mức độ nhẹ.",
    )
    assert result.nodule_ids == [1]
    assert result.nodule_anchors == {1: "seg:s2"}
    size = result.suggestions["nodules.1.size"]
    assert size.value == {"long_mm": 9, "short_mm": 7}
    # the quote is found through the number reader: "9 x 7 mm" was dictated in words
    assert (size.evidence.source, size.evidence.segment_id) == ("slm", "s2")
    assert size.evidence.quote == "9 x 7 mm"
    evolution = result.suggestions["nodules.1.evolution"]  # I01, inferred by the LLM
    assert (evolution.value, evolution.evidence.segment_id) == ("baseline", "s1")
    assert result.suggestions["exam.comparison"].value == "none"
    assert result.suggestions["coronary.calcification"].evidence.segment_id == "s3"


def test_values_the_form_does_not_accept_are_dropped(lung) -> None:
    answer = {
        "schema_version": "0.1",
        "fields": {
            "exam.comparison": {"value": "yesterday", "quote": "x"},
            "gland.echotexture": {"value": "normal", "quote": "x"},
            "exam.known_lung_cancer": {"value": "có", "quote": "x"},
            "lungs.nodule_count": {"value": "none", "quote": "không thấy nốt"},
        },
        "nodules": [],
    }
    result = read(lung, answer, "không thấy nốt")
    assert set(result.suggestions) == {"lungs.nodule_count"}


def test_a_nodule_whose_quote_is_nowhere_is_anchored_to_this_answer(lung) -> None:
    answer = {
        "schema_version": "0.1",
        "fields": {},
        "nodules": [
            {"quote": "nốt thùy lưỡi", "fields": {"lobe": {"value": "lingula", "quote": None}}},
            {"quote": "nốt kính mờ", "fields": {}},
        ],
    }
    result = read(lung, answer, "có nốt kính mờ ở thùy dưới phổi trái")
    assert result.nodule_anchors == {1: "slm:abc123:0", 2: "seg:s1"}
    assert result.suggestions["nodules.1.lobe"].evidence.segment_id == "s1"  # the last line


def test_two_nodules_in_one_line_get_ordinal_anchors(lung) -> None:
    answer = {
        "schema_version": "0.1",
        "fields": {},
        "nodules": [{"quote": "nốt đặc", "fields": {}}, {"quote": "nốt kính mờ", "fields": {}}],
    }
    result = read(lung, answer, "một nốt đặc và một nốt kính mờ")
    assert [a.split(":")[:3] for a in result.nodule_anchors.values()] == [
        ["seg", "s1", "1"],
        ["seg", "s1", "2"],
    ]


def test_an_answer_of_another_shape_is_refused() -> None:
    with pytest.raises(ValueError):
        LungExtraction.model_validate({"schema_version": "0.1", "lesions": []})
    with pytest.raises(ValueError):
        LungExtraction.model_validate({"schema_version": "1.2", "fields": {}})


@pytest.mark.parametrize("quote", ["khối cạnh đốt sống t4", "khối cạnh đốt sống tirads 4"])
def test_a_quote_with_t4_is_found_also_when_an_older_answer_wrote_it_as_a_level(
    lung, quote: str
) -> None:
    answer = {"schema_version": "0.1", "fields": {}, "nodules": [{"quote": quote, "fields": {}}]}
    result = read(lung, answer, "tim không to", "có khối cạnh đốt sống T4 kích thước 9 nhân 7")
    assert result.nodule_anchors == {1: "seg:s2"}


@pytest.mark.parametrize("quote", ["nốt ổn định 2 năm nay", "nốt ổn định 25 nay"])
def test_a_quote_with_years_is_found_also_when_an_older_answer_read_a_five(
    lung, quote: str
) -> None:
    answer = {"schema_version": "0.1", "fields": {}, "nodules": [{"quote": quote, "fields": {}}]}
    result = read(lung, answer, "tim không to", "có nốt ổn định hai năm nay")
    assert result.nodule_anchors == {1: "seg:s2"}


@pytest.mark.parametrize("version", ["v1", "v2"])
@pytest.mark.parametrize("form_id", ["lungrads-2022", "lungrads-2026"])
def test_every_prompt_version_builds_and_its_examples_fit_the_contract(
    form_id: str, version: str
) -> None:
    lung = LungRadsSystem.load(FORMS, form_id)
    request = form_extraction_request(lung.ontology, lung.folder, form_id, version)
    assert f"-{version}-" in request.version and "{{" not in request.system
    shots = (lung.folder / "prompts/extraction" / version / "few_shots.jsonl").read_text("utf-8")
    for line in shots.splitlines():
        shot = json.loads(line)
        jsonschema.validate(shot["gold"], request.schema)
        LungExtraction.model_validate(shot["gold"])
        said = shot["input"]
        entries = [*shot["gold"]["fields"].values()]
        for nodule in shot["gold"]["nodules"]:
            entries += [nodule, *nodule["fields"].values()]
        assert [e["quote"] for e in entries if e["quote"] not in said] == []
        result = read(lung, shot["gold"], *said.splitlines())
        count = sum(len(n["fields"]) for n in shot["gold"]["nodules"]) + len(shot["gold"]["fields"])
        assert len(result.suggestions) == count  # the form accepts every value


def test_each_form_has_its_own_prompt_and_words_to_listen_for() -> None:
    old, new = (LungRadsSystem.load(FORMS, f) for f in ("lungrads-2022", "lungrads-2026"))
    asked = [s.reader().request for s in (old, new)]
    assert [r.version.split("-onto")[0] for r in asked] == ["lungrads-2022", "lungrads-2026"]
    assert all("-v2-" in r.version for r in asked)
    assert "pleural_tenting" in asked[1].system and "pleural_tenting" not in asked[0].system
    assert "đông đặc phân thùy" in new.keyterms() and "đông đặc phân thùy" not in old.keyterms()
    assert max(len(old.keyterms()), len(new.keyterms())) <= 100
