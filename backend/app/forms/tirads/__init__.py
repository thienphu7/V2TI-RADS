"""The TI-RADS ontology: one file of ACR knowledge that the rest of the app is derived from.

``get_ontology()`` loads ``data/forms/tirads-acr-2017/ontology.yaml`` once per process. Like
``messages.tirads``, it is static knowledge shipped with the code, so domain modules may import it;
it is the only data file read at import time.
"""

import logging
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.config import get_settings
from app.forms.tirads.model import (
    Constraint,
    Inference,
    Ontology,
    OntologyField,
    Value,
    Violation,
)
from app.schemas.forms import TIRADS_FORM_ID

__all__ = [
    "PACK_DIR",
    "Constraint",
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
PACK_DIR = REPO_ROOT / "data" / "forms" / TIRADS_FORM_ID
# where the ontology was before it joined its pack; an .env written then may still name it
_OLD_ONTOLOGY_PATH = Path("data/ontology/tirads.yaml")

logger = logging.getLogger(__name__)


def ontology_path() -> Path:
    """Configured ontology file; a relative path falls back to the repository root."""
    path = Path(get_settings().ontology_path)
    if not path.is_absolute() and not path.exists():
        path = REPO_ROOT / path
    if not path.exists() and path == REPO_ROOT / _OLD_ONTOLOGY_PATH:
        moved = PACK_DIR / "ontology.yaml"
        logger.warning("V2R_ONTOLOGY_PATH: %s moved to %s; update .env", _OLD_ONTOLOGY_PATH, moved)
        return moved
    return path


def load_ontology(path: Path) -> Ontology:
    """Read and validate an ontology file."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Ontology.model_validate(raw)


@lru_cache
def get_ontology() -> Ontology:
    """The configured ontology, loaded once."""
    return load_ontology(ontology_path())
