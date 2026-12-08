"""Read the built-in report templates of the Lung-RADS form pack."""

import json
from pathlib import Path

from app.domain.report.lungrads_template import LungReportTemplate

REPO_ROOT = Path(__file__).resolve().parents[3]
LUNGRADS_TEMPLATES_DIR = REPO_ROOT / "data" / "forms" / "lungrads-2022" / "templates"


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
