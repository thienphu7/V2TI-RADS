"""Form packs: one folder per RADS system under ``data/forms/<form_id>/``.

A pack's ``pack.yaml`` names the form and the standard it follows; ``V2R_FORMS`` lists the
forms this deployment offers, the first being the default. Every report records the form id and
version it was made with. Like the ontology, packs are static knowledge read once at start; an
invalid or missing pack stops the start instead of failing a physician later.
"""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.core.config import Settings
from app.core.errors import FormNotEnabledError
from app.forms.ontology import PackOntology, read_pack_ontology
from app.schemas.forms import (
    LUNGRADS_2026_FORM_ID,
    LUNGRADS_FORM_ID,
    TIRADS_FORM_ID,
    TIRADS_FORM_VERSION,
)

__all__ = [
    "LUNGRADS_2026_FORM_ID",
    "LUNGRADS_FORM_ID",
    "TIRADS_FORM_ID",
    "TIRADS_FORM_VERSION",
    "FormPack",
    "FormPackError",
    "FormRegistry",
    "Standard",
    "builtin_forms",
    "enabled_form_ids",
    "load_form_packs",
    "pack_folder",
    "pack_ontology",
]

REPO_ROOT = Path(__file__).resolve().parents[3]
PACK_FILE = "pack.yaml"


class FormPackError(Exception):
    """A form pack is missing or invalid; raised at start, never during a case."""


class Standard(BaseModel):
    """The published standard a form follows (ADR 0012 §1)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str = Field(min_length=1)  # e.g. ACR Lung-RADS
    version: str = Field(min_length=1)  # as the standard names it: 2017, v2022, v2.1
    release: str | None = None  # publication month, e.g. 2022-11
    reference: str | None = None  # where the standard is published (URL or citation)


class FormPack(BaseModel):
    """One RADS system as read from its ``pack.yaml``."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    version: str = Field(min_length=1)
    title: str = Field(min_length=1)  # physician-facing name of the exam
    classification: str = Field(min_length=1)  # the category system, e.g. TI-RADS
    standard: Standard
    modality: str = Field(min_length=1)  # imaging technique code, e.g. US, LDCT, MRI
    locale: str = Field(default="vi-VN", pattern=r"^[a-z]{2,3}(-[A-Z]{2})?$")  # BCP 47 tag


class FormRegistry:
    """The forms enabled in this deployment, in V2R_FORMS order."""

    def __init__(self, packs: list[FormPack], root: Path | None = None) -> None:
        """Keep the packs in the order given; the first is the default.

        ``root`` is the folder the packs were read from (their ontologies are next to them).
        """
        if not packs:
            raise FormPackError("V2R_FORMS names no form")
        self._packs = {p.id: p for p in packs}
        self.root = root or _forms_root("data/forms")

    @property
    def ids(self) -> list[str]:
        """Enabled form ids, default first."""
        return list(self._packs)

    @property
    def default(self) -> FormPack:
        """The form a new report gets when none is named."""
        return next(iter(self._packs.values()))

    def packs(self) -> list[FormPack]:
        """Enabled forms, default first."""
        return list(self._packs.values())

    def get(self, form_id: str) -> FormPack:
        """An enabled form; anything else is refused."""
        pack = self._packs.get(form_id)
        if pack is None:
            raise FormNotEnabledError(
                f"Form {form_id} is not enabled", {"form_id": form_id, "enabled": self.ids}
            )
        return pack


def enabled_form_ids(settings: Settings) -> list[str]:
    """V2R_FORMS as a list: comma-separated, blanks and repeats dropped, order kept."""
    ids = [part.strip() for part in settings.forms.split(",")]
    return list(dict.fromkeys(i for i in ids if i))


def _forms_root(forms_dir: str | Path) -> Path:
    path = Path(forms_dir)
    if not path.is_absolute() and not path.exists():
        path = REPO_ROOT / path
    return path


def load_form_pack(directory: Path) -> FormPack:
    """Read and check one pack; its id must be its folder name."""
    file = directory / PACK_FILE
    if not file.is_file():
        raise FormPackError(f"No form pack {directory.name}: {file} not found")
    try:
        pack = FormPack.model_validate(yaml.safe_load(file.read_text(encoding="utf-8")))
    except (yaml.YAMLError, ValidationError) as exc:
        raise FormPackError(f"Form pack {directory.name} is invalid: {exc}") from exc
    if pack.id != directory.name:
        raise FormPackError(f"Form pack in {directory.name} has id {pack.id}")
    return pack


def load_form_packs(forms_dir: str | Path, enabled: list[str]) -> FormRegistry:
    """The enabled packs from ``forms_dir`` (relative paths fall back to the repository)."""
    root = _forms_root(forms_dir)
    return FormRegistry([load_form_pack(root / form_id) for form_id in enabled], root)


def builtin_forms() -> FormRegistry:
    """TI-RADS alone: what the app offered before forms could be chosen."""
    return load_form_packs("data/forms", [TIRADS_FORM_ID])


def pack_folder(forms_dir: str | Path, form_id: str) -> Path:
    """Folder of one pack (a relative ``forms_dir`` is read from the repository root)."""
    return _forms_root(forms_dir) / form_id


def pack_ontology(forms_dir: str | Path, form_id: str) -> tuple[PackOntology, dict[str, Any]]:
    """The ontology of a pack and its raw mapping, read once per process."""
    return read_pack_ontology(_forms_root(forms_dir) / form_id)
