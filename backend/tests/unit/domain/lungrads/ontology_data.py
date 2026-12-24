"""The Lung-RADS pack ontologies as the tests read it (the domain itself never reads files)."""

from functools import cache
from pathlib import Path
from typing import Any

import yaml

FORMS_DIR = Path(__file__).resolve().parents[5] / "data" / "forms"
V2022, V2026 = "lungrads-2022", "lungrads-2026"


@cache
def load_ontology(form_id: str = V2022) -> dict[str, Any]:
    """Parsed `ontology.yaml`; callers must not mutate it."""
    data: dict[str, Any] = yaml.safe_load(
        (FORMS_DIR / form_id / "ontology.yaml").read_text(encoding="utf-8")
    )
    return data
