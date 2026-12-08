"""Read the built-in report templates and the report wording of the Lung-RADS form pack."""

import json
from pathlib import Path

import yaml

from app.domain.report.lungrads import LungPackWording, wording_from_pack
from app.domain.report.lungrads_template import LungReportTemplate

REPO_ROOT = Path(__file__).resolve().parents[3]
LUNGRADS_PACK_DIR = REPO_ROOT / "data" / "forms" / "lungrads-2022"
LUNGRADS_TEMPLATES_DIR = LUNGRADS_PACK_DIR / "templates"
LUNGRADS_ONTOLOGY = LUNGRADS_PACK_DIR / "ontology.yaml"


def load_lung_wording(path: Path = LUNGRADS_ONTOLOGY) -> LungPackWording:
    """Report phrases and category texts of the pack ontology; a gap raises ``ValueError``."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"{path.name}: not a mapping")
    return wording_from_pack(raw)


def load_lung_templates(directory: Path = LUNGRADS_TEMPLATES_DIR) -> dict[str, LungReportTemplate]:
    """Built-in lung templates by id; an invalid file stops the caller, like the TI-RADS ones."""
    out: dict[str, LungReportTemplate] = {}
    for path in sorted(directory.glob("*.json")):
        raw = json.loads(path.read_text(encoding="utf-8"))
        tpl = LungReportTemplate.model_validate({**raw, "builtin": True})
        if tpl.id in out:
            raise ValueError(f"{path.name}: template id {tpl.id!r} is used twice")
        out[tpl.id] = tpl
    return out
