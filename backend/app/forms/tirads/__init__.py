"""The TI-RADS ontology: one file of ACR knowledge that the rest of the app is derived from.

``get_ontology()`` loads ``data/ontology/tirads.yaml`` once per process. Like
``messages.vi``, it is static knowledge shipped with the code, so domain modules may import it;
it is the only data file read at import time.
"""

from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.forms.tirads.model import (
    Constraint,
    FieldKind,
    Inference,
    Ontology,
    OntologyField,
    Value,
    Violation,
)

__all__ = [
    "Constraint",
    "FieldKind",
    "Inference",
    "Ontology",
    "OntologyField",
    "Value",
    "Violation",
    "get_ontology",
    "load_ontology",
    "ontology_path",
]

REPO_ROOT = Path(__file__).resolve().parents[4]


def ontology_path() -> Path:
    """Configured ontology file; a relative path falls back to the repository root."""
    path = Path(get_settings().ontology_path)
    if not path.is_absolute() and not path.exists():
        path = REPO_ROOT / path
    return path


def load_ontology(path: Path) -> Ontology:
    """Read and validate an ontology file."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Ontology.model_validate(raw)


@lru_cache
def get_ontology() -> Ontology:
    """The configured ontology, loaded once."""
    return load_ontology(ontology_path())
