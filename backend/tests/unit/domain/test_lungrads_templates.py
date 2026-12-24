"""Built-in report templates of the Lung-RADS form pack."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import get_settings
from app.domain.lungrads.template import (
    LUNGRADS_FORM_ID,
    LungBlockType,
    LungReportTemplate,
    LungTemplateKind,
)
from app.services.rads.lungrads import load_lung_templates
from app.services.reports import load_builtin_templates

TEMPLATES_DIR = Path("data/forms/lungrads-2022/templates")

# print order of the department's sample reports (docs/lungrads-report.md)
SAMPLE_ORDER = [
    LungBlockType.COMPARISON,
    LungBlockType.LUNGS_AIRWAYS,
    LungBlockType.PLEURA,
    LungBlockType.LYMPH_NODES,
    LungBlockType.HEART,
    LungBlockType.GREAT_VESSELS,
    LungBlockType.CORONARY,
    LungBlockType.ESOPHAGUS,
    LungBlockType.BONES,
    LungBlockType.SOFT_TISSUE,
    LungBlockType.BREAST,
    LungBlockType.NECK_BASE,
    LungBlockType.ADRENAL,
    LungBlockType.UPPER_ABDOMEN,
    LungBlockType.DEVICES,
]


@pytest.fixture(scope="module")
def templates() -> dict[str, LungReportTemplate]:
    return load_lung_templates(TEMPLATES_DIR)


def test_pack_ships_a_normal_and_a_nodule_template(templates) -> None:
    assert {t.kind for t in templates.values()} == {
        LungTemplateKind.NORMAL,
        LungTemplateKind.NODULE,
    }
    assert all(t.builtin and t.form_id == LUNGRADS_FORM_ID for t in templates.values())


def test_blocks_follow_the_sample_report_order(templates) -> None:
    for tpl in templates.values():
        assert [b.type for b in tpl.blocks] == SAMPLE_ORDER, tpl.id


def test_breast_line_only_in_the_normal_template(templates) -> None:
    # the department normal template prints "Tuyến vú hai bên"; samples with nodules do not
    breast = {
        t.kind: next(b for b in t.blocks if b.type is LungBlockType.BREAST)
        for t in templates.values()
    }
    assert breast[LungTemplateKind.NORMAL].enabled
    assert not breast[LungTemplateKind.NODULE].enabled


def test_tirads_loader_does_not_pick_up_lung_templates() -> None:
    thyroid = load_builtin_templates(get_settings().templates_dir)
    assert not set(thyroid) & set(load_lung_templates(TEMPLATES_DIR))


def test_custom_block_needs_text() -> None:
    with pytest.raises(ValidationError):
        LungReportTemplate.model_validate(
            {
                "id": "x",
                "name": "x",
                "kind": "custom",
                "technique": "x",
                "blocks": [{"type": "custom"}],
            }
        )


def test_block_listed_twice_is_rejected() -> None:
    with pytest.raises(ValidationError, match="pleura"):
        LungReportTemplate.model_validate(
            {
                "id": "x",
                "name": "x",
                "kind": "custom",
                "technique": "x",
                "blocks": [{"type": "pleura"}, {"type": "pleura"}],
            }
        )


def test_duplicate_template_id_stops_the_loader(tmp_path: Path) -> None:
    raw = json.loads((TEMPLATES_DIR / "normal.json").read_text(encoding="utf-8"))
    for name in ("a.json", "b.json"):
        (tmp_path / name).write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(ValueError, match="used twice"):
        load_lung_templates(tmp_path)
