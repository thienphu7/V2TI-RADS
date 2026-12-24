"""The TI-RADS form pack is where the app reads TI-RADS from, also with an .env from before."""

import logging
import shutil
from pathlib import Path

import pytest

from app.core.config import Settings
from app.forms import tirads
from app.services.reports import configured_templates, load_builtin_templates


def _path_with(monkeypatch: pytest.MonkeyPatch, value: str) -> Path:
    monkeypatch.setattr(tirads, "get_settings", lambda: Settings(ontology_path=value))
    return tirads.ontology_path()


def test_the_default_ontology_is_the_packs(monkeypatch: pytest.MonkeyPatch) -> None:
    default = Settings.model_fields["ontology_path"].default
    assert _path_with(monkeypatch, default).samefile(tirads.PACK_DIR / "ontology.yaml")


def test_an_old_ontology_path_still_works_and_is_reported(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.WARNING):
        path = _path_with(monkeypatch, "data/ontology/tirads.yaml")
    assert path == tirads.PACK_DIR / "ontology.yaml"
    assert "V2R_ONTOLOGY_PATH" in caplog.text


def test_a_wrong_ontology_path_is_not_replaced(monkeypatch: pytest.MonkeyPatch) -> None:
    assert not _path_with(monkeypatch, "data/ontology/typo.yaml").exists()


def test_templates_come_from_the_pack_unless_the_folder_has_some(tmp_path: Path) -> None:
    assert sorted(load_builtin_templates()) == sorted(configured_templates("data/templates"))
    assert len(load_builtin_templates()) == 4
    shutil.copy(tirads.PACK_DIR / "templates" / "normal.json", tmp_path)
    assert len(configured_templates(str(tmp_path))) == 1
