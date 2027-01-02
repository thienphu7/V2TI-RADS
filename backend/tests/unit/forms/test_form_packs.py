"""Form packs: one folder per RADS system under data/forms/, enabled by V2R_FORMS."""

import subprocess
from pathlib import Path

import pytest

from app.core.config import Settings
from app.core.errors import FormNotEnabledError
from app.forms import TIRADS_FORM_ID, FormPackError, enabled_form_ids, load_form_packs

FORMS_DIR = "data/forms"


def write_pack(root: Path, form_id: str, folder: str | None = None, **extra: str) -> None:
    directory = root / (folder or form_id)
    directory.mkdir(parents=True)
    lines = [
        f"id: {form_id}",
        'version: "0.1"',
        f"title: Mẫu {form_id}",
        "classification: X-RADS",
        "standard:",
        "  name: Synthetic",
        '  version: "2026"',
        "modality: US",
        *(f"{key}: {value}" for key, value in extra.items()),
    ]
    (directory / "pack.yaml").write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_the_builtin_tirads_pack_describes_todays_form() -> None:
    forms = load_form_packs(FORMS_DIR, [TIRADS_FORM_ID])
    pack = forms.default
    assert pack.id == "tirads-acr-2017"
    assert pack.version == "1.0"
    assert pack.classification == "TI-RADS"
    assert pack.standard.name == "ACR TI-RADS"
    assert pack.standard.version == "2017"
    assert pack.modality == "US"
    assert pack.locale == "vi-VN"
    assert forms.ids == ["tirads-acr-2017"]


def test_every_pack_in_the_repository_loads() -> None:
    # A pack that is not enabled yet must still be valid, so a broken one shows in CI, not on the
    # day a deployment turns it on.
    root = Path(__file__).resolve().parents[4] / FORMS_DIR
    ids = sorted(d.name for d in root.iterdir() if (d / "pack.yaml").is_file())
    assert {"tirads-acr-2017", "lungrads-2022", "lungrads-2026"} <= set(ids)
    forms = load_form_packs(FORMS_DIR, ids)
    assert forms.ids == ids


def test_the_lung_rads_pack_reads_as_written_in_pr_90() -> None:
    lung = load_form_packs(FORMS_DIR, ["lungrads-2022"]).default
    assert lung.classification == "Lung-RADS"
    assert (lung.standard.name, lung.standard.version) == ("ACR Lung-RADS", "v2022")
    assert lung.standard.release == "2022-11"
    assert lung.standard.reference is not None
    assert lung.modality == "LDCT"
    assert lung.locale == "vi-VN"


def test_both_lung_rads_packs_are_drafts_of_their_own_version() -> None:
    packs = load_form_packs(FORMS_DIR, ["lungrads-2022", "lungrads-2026"]).packs()
    assert [(p.standard.version, p.standard.release) for p in packs] == [
        ("v2022", "2022-11"),
        ("v2026", "2026-11"),
    ]
    assert all(p.version.endswith("-draft") for p in packs)
    assert len({p.title for p in packs}) == 2


def test_no_setting_offers_a_draft_before_a_physician_confirms_it() -> None:
    """ADR 0015, 0017: neither the default, a deployment file nor the demo turns a draft on.

    Lung-RADS v2022 is the one draft the owner offers.
    """
    ids = [p.parent.name for p in Path(FORMS_DIR).glob("*/pack.yaml")]
    packs = load_form_packs(FORMS_DIR, ids).packs()
    drafts = {p.id for p in packs if p.version.endswith("-draft")} - {"lungrads-2022"}
    assert {"lungrads-2026", "pirads-2-1", "birads-us-2025"} <= drafts
    offered = Settings(_env_file=None).forms
    root = Path(__file__).resolve().parents[4]
    tracked = subprocess.run(
        ["git", "grep", "-hE", r"V2R_FORMS[\"']?\s*[:=]", "--", ".", ":!backend/tests"],
        cwd=root,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout.splitlines()
    assert tracked  # the example settings name the variable
    assert not [(d, line) for d in drafts for line in [offered, *tracked] if d in line]


def test_an_unknown_key_in_a_pack_is_refused(tmp_path: Path) -> None:
    write_pack(tmp_path, "a-rads", colour="red")
    with pytest.raises(FormPackError, match="colour"):
        load_form_packs(tmp_path, ["a-rads"])


def test_a_pack_locale_is_a_language_tag(tmp_path: Path) -> None:
    write_pack(tmp_path, "a-rads", locale="vietnamese")
    with pytest.raises(FormPackError, match="locale"):
        load_form_packs(tmp_path, ["a-rads"])


def test_the_first_enabled_form_is_the_default(tmp_path: Path) -> None:
    write_pack(tmp_path, "a-rads")
    write_pack(tmp_path, "b-rads")
    forms = load_form_packs(tmp_path, ["b-rads", "a-rads"])
    assert forms.default.id == "b-rads"
    assert forms.ids == ["b-rads", "a-rads"]
    assert forms.get("a-rads").title == "Mẫu a-rads"


def test_an_enabled_form_without_a_pack_stops_the_start(tmp_path: Path) -> None:
    write_pack(tmp_path, "a-rads")
    with pytest.raises(FormPackError, match="z-rads"):
        load_form_packs(tmp_path, ["a-rads", "z-rads"])


def test_a_pack_must_live_in_the_folder_named_after_its_id(tmp_path: Path) -> None:
    write_pack(tmp_path, "a-rads", folder="other")
    with pytest.raises(FormPackError, match="other"):
        load_form_packs(tmp_path, ["other"])


def test_an_invalid_pack_stops_the_start(tmp_path: Path) -> None:
    write_pack(tmp_path, "a-rads", locale="[")
    with pytest.raises(FormPackError, match="a-rads"):
        load_form_packs(tmp_path, ["a-rads"])


def test_at_least_one_form_must_be_enabled(tmp_path: Path) -> None:
    with pytest.raises(FormPackError):
        load_form_packs(tmp_path, [])


def test_a_form_that_is_not_enabled_is_refused() -> None:
    forms = load_form_packs(FORMS_DIR, [TIRADS_FORM_ID])
    with pytest.raises(FormNotEnabledError):
        forms.get("lungrads-2022")


def test_v2t_forms_lists_the_enabled_forms_in_order() -> None:
    assert enabled_form_ids(Settings(forms=" tirads-acr-2017 , lungrads-2022,")) == [
        "tirads-acr-2017",
        "lungrads-2022",
    ]
    assert enabled_form_ids(Settings()) == ["tirads-acr-2017"]
    assert enabled_form_ids(Settings(forms="a-rads,a-rads")) == ["a-rads"]
