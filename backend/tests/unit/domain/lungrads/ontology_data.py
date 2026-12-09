"""The Lung-RADS pack ontology as the tests read it (the domain itself never reads files)."""

from functools import cache
from pathlib import Path
from typing import Any

import yaml

ONTOLOGY_PATH = (
    Path(__file__).resolve().parents[5] / "data" / "forms" / "lungrads-2022" / "ontology.yaml"
)


@cache
def load_ontology() -> dict[str, Any]:
    """Parsed `ontology.yaml`; callers must not mutate it."""
    data: dict[str, Any] = yaml.safe_load(ONTOLOGY_PATH.read_text(encoding="utf-8"))
    return data
