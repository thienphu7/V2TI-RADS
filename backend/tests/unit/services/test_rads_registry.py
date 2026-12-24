"""The registry finds each RADS system by form id; shared code never needs its name."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import BaseModel, ConfigDict

from app.forms.request import SLM_OPTIONS, ExtractionRequest
from app.schemas.extraction import TiradsExtraction
from app.schemas.lungrads import LungExtraction
from app.services.rads.base import AnswerSlot, LlmReader
from app.services.rads.registry import RadsContext, RadsRegistry
from app.services.reports import load_rules
from app.services.slm import SlmRunner

TIRADS, LUNG, LUNG_2026 = "tirads-acr-2017", "lungrads-2022", "lungrads-2026"


@pytest.fixture
def context() -> RadsContext:
    return RadsContext(Path("data/forms").resolve(), load_rules())


def test_each_built_in_system_answers_for_its_form(context) -> None:
    registry = RadsRegistry(context, [TIRADS, LUNG])

    assert [s.form_id for s in registry.active()] == [TIRADS, LUNG]
    readers = [s.reader() for s in registry.active()]
    assert [r.answer.model for r in readers] == [TiradsExtraction, LungExtraction]
    assert readers[0].request.version != readers[1].request.version


def test_tirads_is_active_even_when_it_is_not_offered(context) -> None:
    """Reports saved before forms existed are TI-RADS ones, whatever V2R_FORMS lists."""
    assert [s.form_id for s in RadsRegistry(context, [LUNG]).active()] == [TIRADS, LUNG]


def test_a_known_system_is_found_even_when_it_is_not_offered(context) -> None:
    registry = RadsRegistry(context, [TIRADS])

    system = registry.get(LUNG)

    assert system is not None and system.form_id == LUNG
    assert LUNG not in [s.form_id for s in registry.active()]
    assert registry.get(LUNG) is system  # the pack is read once


def test_the_two_lung_versions_stand_side_by_side(context) -> None:
    registry = RadsRegistry(context, [TIRADS, LUNG_2026])

    offered, old = registry.get(LUNG_2026), registry.get(LUNG)

    assert offered is not None and old is not None
    assert [s.form_id for s in registry.active()] == [TIRADS, LUNG_2026]
    versions = [s.field_definitions()["rules_version"] for s in (old, offered)]
    assert versions == ["ACR-LungRADS-v2022", "ACR-LungRADS-v2026"]
    assert old.reader().request.version.startswith("lungrads-2022-")
    assert offered.reader().request.version.startswith("lungrads-2026-")
    assert old.answer == offered.answer  # one stored key for both


def test_a_form_without_a_system_is_unknown_not_an_error(context) -> None:
    registry = RadsRegistry(context, [TIRADS, "other-rads"])

    assert "other-rads" not in registry
    assert registry.get("other-rads") is None
    assert [s.form_id for s in registry.active()] == [TIRADS]


class _Answer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    schema_version: str


class _Client:
    model = "fake"

    def __init__(self, answer: dict[str, Any]) -> None:
        self.answer = json.dumps(answer)

    async def complete_json(self, messages: Any, schema: Any, options: Any) -> str:
        return self.answer

    async def aclose(self) -> None: ...


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("form_id", "key"), [(TIRADS, "extraction"), (LUNG, "lungrads_extraction")]
)
async def test_the_runner_stores_an_answer_where_its_system_says(context, form_id, key) -> None:
    system = RadsRegistry(context, [TIRADS, LUNG]).get(form_id)
    assert system is not None
    empty = {"schema_version": "0.1", "fields": {}, "nodules": []}
    if form_id == TIRADS:
        case = Path("eval/slm/data/cases.jsonl").read_text(encoding="utf-8").splitlines()[0]
        empty = json.loads(case)["gold"]
    runner = SlmRunner(_Client(empty), {form_id: system.reader()}, lambda *_: None)

    record = await runner.run("digest", "text", form_id)

    assert record.error_code is None
    answers = {k: getattr(record, k) for k in ("extraction", "lungrads_extraction")}
    assert [k for k, v in answers.items() if v is not None] == [key]


def test_each_form_says_how_its_dictation_is_read() -> None:
    request = ExtractionRequest("s", (), {}, dict(SLM_OPTIONS), "v")
    slot = AnswerSlot(_Answer)
    readers = {
        "other": LlmReader(request, slot),
        "thyroid": LlmReader(request, slot, level_shorthand=True, years=False),
    }
    runner = SlmRunner(_Client({}), readers, lambda *_: None)
    said = ["T4, bỏ thuốc ba mươi năm"]
    assert runner.input_for("other", said) == "t4 bỏ thuốc 30 năm"
    assert runner.input_for("thyroid", said) == "tirads 4 bỏ thuốc 35"


@pytest.mark.anyio
async def test_the_runner_validates_with_the_answer_model_of_the_form() -> None:
    request = ExtractionRequest("s", (), {}, dict(SLM_OPTIONS), "v")
    reader = LlmReader(request, AnswerSlot(_Answer))
    runner = SlmRunner(_Client({"unexpected": 1}), {"other-rads": reader}, lambda *_: None)

    assert (await runner.run("d", "t", "other-rads")).error_code == "SLM_INVALID_OUTPUT"
    assert runner.request_for("not-read") is None
