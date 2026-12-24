import json
from pathlib import Path

import jsonschema
import pytest

from app.domain.common.extraction_result import SegmentInput
from app.domain.common.fields import merge
from app.domain.tirads.dictation.extraction import extract
from app.domain.tirads.fields import TIRADS_REGISTRY
from app.messages.tirads import OPTION_LABELS
from app.services.reports import to_contract

SCHEMA = json.loads(
    Path("data/forms/tirads-acr-2017/schemas/tirads_extraction.schema.json").read_text(
        encoding="utf-8"
    )
)
NODULE = ("properties", "nodules", "items", "properties")
NON_MASS = ("properties", "non_mass_lesions", "items", "properties")
GLAND = ("properties", "gland", "properties")
LYMPH = ("properties", "lymph_nodes", "properties", "right", "properties")

# schema enum (path) -> app choice list it must equal; the SLM benchmark uses the same schema
ENUMS = [
    ((*GLAND, "echotexture"), "gland.echotexture", ()),
    ((*GLAND, "vascularity"), "gland.vascularity", ()),
    ((*NODULE, "location", "properties", "lobe"), "nodule.lobe", ()),
    ((*NODULE, "location", "properties", "segment"), "nodule.segment", ()),
    ((*NODULE, "composition", "properties", "value"), "nodule.composition", ()),
    ((*NODULE, "predominant", "properties", "value"), "nodule.predominant", ()),
    ((*NODULE, "echogenicity", "properties", "value"), "nodule.echogenicity", ()),
    ((*NODULE, "shape", "properties", "value"), "nodule.shape", ()),
    ((*NODULE, "margin", "properties", "value"), "nodule.margin", ()),
    ((*NODULE, "definition", "properties", "value"), "nodule.definition", ()),
    ((*NODULE, "echogenic_foci", "properties", "value", "items"), "nodule.echogenic_foci", ()),
    ((*NODULE, "physician_tirads", "properties", "value"), "nodule.physician_tirads", ()),
    ((*NON_MASS, "kind"), "nodule.kind", ("nodule",)),
    ((*NON_MASS, "margin", "properties", "value"), "nodule.margin", ()),
    ((*NON_MASS, "definition", "properties", "value"), "nodule.definition", ()),
    ((*LYMPH, "impression"), "lymph.status", ()),
]


def _enum(path: tuple[str, ...]) -> set[str]:
    node = SCHEMA
    for key in path:
        node = node[key]
    return {v for v in node["enum"] if v is not None}


@pytest.mark.parametrize(("path", "key", "app_only"), ENUMS, ids=[e[1] for e in ENUMS])
def test_schema_enum_matches_app_choices(path, key, app_only) -> None:
    assert _enum(path) == set(OPTION_LABELS[key]) - set(app_only)


def test_effective_findings_match_the_extraction_schema() -> None:
    ex = extract(
        [
            SegmentInput("a", "thùy phải kích thước 11 nhân 11 nhân 58"),
            SegmentInput(
                "b", "thùy phải 1/3 dưới có nhân đặc rất giảm âm bờ không đều trục song song"
            ),
            SegmentInput("c", "không có vi vôi hóa kích thước 4.2 2.7 5.2 T5"),
            SegmentInput("d", "thùy trái 1/3 trên có dải giảm âm không tạo khối kích thước 3"),
            SegmentInput("e", "hạch cổ phải không thấy hạch bệnh lý"),
            SegmentInput("f", "kết luận nhân rất giảm âm thùy phải T5"),
        ]
    )
    fields, ids = merge(ex, {}, TIRADS_REGISTRY)
    contract = to_contract(fields, ids).model_dump(mode="json")
    jsonschema.validate(contract, SCHEMA)
    assert contract["nodules"][0]["composition"] == {"value": "solid", "evidence": "đặc"}
    assert [n["kind"] for n in contract["non_mass_lesions"]] == ["hypoechoic_band"]
    assert len(contract["nodules"]) == 1
    assert contract["lymph_nodes"]["right"]["impression"] == "normal"


def test_empty_case_matches_the_extraction_schema() -> None:
    fields, ids = merge(extract([]), {}, TIRADS_REGISTRY)
    jsonschema.validate(to_contract(fields, ids).model_dump(mode="json"), SCHEMA)
