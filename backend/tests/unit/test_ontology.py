"""The ontology is the single source of TI-RADS knowledge; these tests keep its consumers honest."""

import typing
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from app.domain.common.extraction_result import SegmentInput
from app.domain.common.fields import merge
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.fields import TIRADS_REGISTRY
from app.domain.tirads.findings import assess_nodule
from app.domain.tirads.validation import check_nodule
from app.forms.tirads import Ontology, get_ontology, ontology_path
from app.forms.tirads.export import stale_files
from app.forms.tirads.prompt import system_prompt
from app.schemas import extraction as contract

ONTO = get_ontology()

# How a `say` phrase is dictated in context, and where the normalizer must put its value.
CONTEXTS: dict[str, tuple[str, str]] = {
    "gland.echotexture": ("{say}", "gland.echotexture"),
    "gland.vascularity": ("{say}", "gland.vascularity"),
    "nodule.kind": ("thùy phải có {say}", "nodules.1.kind"),
    "nodule.lobe": ("{say} có nhân đặc", "nodules.1.lobe"),
    "nodule.segment": ("thùy phải {say} có nhân đặc", "nodules.1.segment"),
    "nodule.composition": ("thùy phải có nhân {say}", "nodules.1.composition"),
    "nodule.predominant": ("thùy phải có nhân hỗn hợp {say}", "nodules.1.predominant"),
    "nodule.echogenicity": ("thùy phải có nhân đặc {say}", "nodules.1.echogenicity"),
    "nodule.shape": ("thùy phải có nhân đặc {say}", "nodules.1.shape"),
    "nodule.margin": ("thùy phải có nhân đặc {say}", "nodules.1.margin"),
    "nodule.definition": ("thùy phải có nhân đặc {say}", "nodules.1.definition"),
    "nodule.echogenic_foci": ("thùy phải có nhân đặc {say}", "nodules.1.echogenic_foci"),
    "lymph.status": ("hạch cổ phải {say}", "lymph.right.status"),
    "postop.procedure": ("{say}", "postop.procedure"),
    "postop.remnant": ("{say}", "postop.remnant"),
}
SAID = [
    (key, value, phrase)
    for key, spec in ONTO.fields.items()
    for value, val in spec.values.items()
    for phrase in val.say
]


def test_generated_files_are_up_to_date() -> None:
    assert stale_files(ONTO) == [], "run `make ontology` and commit the result"


@pytest.mark.parametrize(("key", "value", "phrase"), SAID, ids=[f"{k}={v}:{p}" for k, v, p in SAID])
def test_every_prompt_phrase_is_read_back_as_its_value(key: str, value: str, phrase: str) -> None:
    """The prompt teaches the SLM `phrase -> value`; the rule-based normalizer must agree."""
    assert key in CONTEXTS, f"add a dictation context for {key}"
    template, path = CONTEXTS[key]
    if key == "lymph.status" and value == "normal":
        template = "{say}"  # "không thấy hạch bệnh lý" names no side and applies to both
    ex = extract([SegmentInput("s", template.format(say=phrase))])
    got = ex.suggestions.get(path)
    assert got is not None, f"{phrase!r} not read into {path}"
    assert got.value == value or (isinstance(got.value, list) and value in got.value)


LITERALS = {
    "nodule.lobe": contract.Lobe,
    "nodule.segment": contract.Segment,
    "nodule.composition": contract.Composition,
    "nodule.predominant": contract.Predominant,
    "nodule.echogenicity": contract.Echogenicity,
    "nodule.shape": contract.Shape,
    "nodule.margin": contract.Margin,
    "nodule.definition": contract.Definition,
    "nodule.echogenic_foci": contract.EchogenicFocus,
    "nodule.physician_tirads": contract.TrLevel,
    "lymph.status": contract.LymphImpression,
    "postop.procedure": contract.PostopProcedure,
    "postop.remnant": contract.PostopRemnant,
}


@pytest.mark.parametrize("key", LITERALS)
def test_contract_literals_equal_ontology_values(key: str) -> None:
    assert set(typing.get_args(LITERALS[key])) == set(ONTO.values(key))


def test_non_mass_literal_equals_ontology() -> None:
    kinds = {v for v, val in ONTO.field("nodule.kind").values.items() if not val.nodule_only}
    assert set(typing.get_args(contract.NonMassKind)) == kinds


def test_prompt_names_every_said_value_and_every_inference() -> None:
    text = system_prompt(ONTO)
    assert "{{" not in text
    for key, value, phrase in SAID:
        if ONTO.field(key).prompt is not None:
            assert f'"{phrase}"' in text and value in text, (key, value)
    for rule in ONTO.inferences:
        assert rule.prompt in text


def _issues(rules, line: str) -> dict[str, object]:
    fields, ids = merge(extract([SegmentInput("s", line)]), {}, TIRADS_REGISTRY)
    assessment = assess_nodule(fields, ids[0], rules)
    return {i.code: i for i in check_nodule(ids[0], "Nốt 1", fields, assessment)}


@pytest.mark.parametrize(
    ("line", "code", "fragment"),
    [
        ("thùy phải có nang giảm âm kích thước 5", "CYSTIC_NOT_ANECHOIC", "nang"),
        ("thùy phải có nhân đặc trống âm kích thước 5", "ANECHOIC_NOT_CYSTIC", "đặc"),
        (
            "thùy phải có nhân bọt biển trục vuông góc kích thước 5",
            "SPONGIFORM_CONFLICT",
            "cao hơn rộng",
        ),
        ("thùy phải có nhân đặc chủ yếu đặc kích thước 5", "PREDOMINANT_NOT_MIXED", "đặc"),
    ],
)
def test_constraint_becomes_a_physician_check(rules, line: str, code: str, fragment: str) -> None:
    issue = _issues(rules, line).get(code)
    assert issue is not None
    assert fragment in issue.message  # type: ignore[attr-defined]


def test_consistent_nodule_breaks_no_constraint(rules) -> None:
    codes = _issues(
        rules, "thùy phải có nhân hỗn hợp chủ yếu đặc giảm âm bờ đều trục song song kích thước 9"
    )
    assert not set(codes) & {c.id for c in ONTO.constraints}


def test_ontology_rejects_a_constraint_on_an_unknown_value() -> None:
    raw = yaml.safe_load(Path(ontology_path()).read_text(encoding="utf-8"))
    raw["constraints"][0]["forbid"] = {"echogenicity": ["glowing"]}
    with pytest.raises(ValidationError, match="glowing"):
        Ontology.model_validate(raw)


def test_ontology_rejects_a_scored_value_without_points() -> None:
    raw = yaml.safe_load(Path(ontology_path()).read_text(encoding="utf-8"))
    del raw["fields"]["nodule.margin"]["values"]["smooth"]["points"]
    with pytest.raises(ValidationError, match="without points"):
        Ontology.model_validate(raw)


BENCH_CASES = Path("eval/slm/data/cases.jsonl")


@pytest.mark.skipif(not BENCH_CASES.exists(), reason="benchmark data not present")
def test_benchmark_gold_fits_the_ontology() -> None:
    """An ontology change that invalidates the SLM gold must rebuild it (build_dataset.py)."""
    import json

    import jsonschema

    from app.forms.tirads.artifacts import extraction_schema

    schema = extraction_schema(ONTO)
    for line in BENCH_CASES.read_text(encoding="utf-8").splitlines():
        case = json.loads(line)
        jsonschema.validate(case["gold"], schema)
