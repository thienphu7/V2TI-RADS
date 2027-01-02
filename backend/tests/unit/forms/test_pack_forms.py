"""What every form made from a pack brings along: prompt, few-shots and built-in templates."""

import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import TypeAdapter

from app.domain.common.negation import DenialCheck, pack_normal
from app.forms import pack_ontology
from app.forms.extraction import form_extraction_request
from app.forms.fields import FieldKind
from app.forms.ontology import PackOntology
from app.forms.report import pack_report
from app.schemas.form_answer import FormAnswer
from app.schemas.templates import ReportTemplate

ROOT = Path("data/forms")
CASES = Path("eval/packs/data")
READY = sorted(
    p.parents[2].name
    for p in ROOT.glob("*/prompts/extraction/v1")
    if "\nreport:\n" in (p.parents[2] / "ontology.yaml").read_text(encoding="utf-8")
)
every_form = pytest.mark.parametrize("form", READY)


def shots(form: str) -> list[dict[str, Any]]:
    """The few-shot examples of a form."""
    path = ROOT / form / "prompts" / "extraction" / "v1" / "few_shots.jsonl"
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def dictation(shot: dict[str, Any]) -> str:
    """Everything the few-shot dictates, as one text."""
    return str(shot["input"]).casefold()


def wrong(onto: PackOntology, key: str, value: Any) -> bool:
    """Whether the answer schema would refuse a value."""
    spec, listed = onto.fields[key], set(onto.values_of(key))
    if spec.kind is FieldKind.MULTI:
        return not isinstance(value, list) or not set(value) <= listed
    if spec.kind is FieldKind.CHOICE:
        return value not in listed
    if spec.kind is FieldKind.DIMS:
        axes = spec.axes or ("long_mm", "short_mm")
        return axes[0] not in value or not set(value) <= set(axes)
    kinds: dict[FieldKind, Any] = {FieldKind.FLAG: bool, FieldKind.NUMBER: int | float}
    return not isinstance(value, kinds.get(spec.kind, str))


@every_form
def test_the_request_is_complete(form: str) -> None:
    onto, _ = pack_ontology(ROOT, form)
    request = form_extraction_request(onto, ROOT / form, form)
    assert "{{" not in request.system
    assert len(request.few_shot) == 2 * len(shots(form)) >= 8


@every_form
def test_few_shots_are_right_answers_to_what_they_dictate(form: str) -> None:
    onto, _ = pack_ontology(ROOT, form)
    for shot in shots(form):
        answer = TypeAdapter(FormAnswer).validate_python(shot["gold"])
        assert answer.schema_version == onto.extraction_schema_version
        said = dictation(shot)
        rows = [("", shot["gold"]["fields"])]
        rows += [("nodule.", n["fields"]) for n in shot["gold"]["nodules"]]
        quotes = [n["quote"] for n in shot["gold"]["nodules"]]
        for prefix, fields in rows:
            for key, got in fields.items():
                assert not wrong(onto, prefix + key, got["value"]), (key, got)
                quotes.append(got["quote"])
        assert [q for q in quotes if not q or q.casefold() not in said] == []


@every_form
def test_no_few_shot_value_is_withheld_as_denied_by_its_own_quote(form: str) -> None:
    onto, _ = pack_ontology(ROOT, form)
    check = DenialCheck(onto, pack_normal(onto))
    for shot in shots(form):
        rows = [("", shot["gold"]["fields"])]
        rows += [("nodule.", n["fields"]) for n in shot["gold"]["nodules"]]
        for prefix, fields in rows:
            for key, got in fields.items():
                denied = check.denied_part(prefix + key, got["value"], got["quote"])
                assert denied is None, (key, got)


@every_form
def test_no_few_shot_repeats_an_evaluation_case(form: str) -> None:
    path = CASES / f"{form}.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    cases = {str(json.loads(x)["input"]).casefold() for x in lines if x.strip()}
    assert not cases & {dictation(s) for s in shots(form)}


@every_form
def test_the_two_built_in_templates_hold_every_section(form: str) -> None:
    onto, _ = pack_ontology(ROOT, form)
    layout = pack_report(onto)
    found = [
        ReportTemplate.model_validate_json(p.read_text(encoding="utf-8"))
        for p in sorted((ROOT / form / "templates").glob("*.json"))
    ]
    assert sorted(t.kind.value for t in found) == ["nodule", "normal"]
    for tpl in found:
        sections = [(b.id, b.title) for b in tpl.blocks if b.id]
        assert sections == [(k, s.title) for k, s in layout.sections.items()]
        assert tpl.technique == onto.standard.technique_default
