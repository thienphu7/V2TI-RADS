"""Import rules between layers and between RADS systems (docs/CONVENTIONS.md §2).

Two systems never import each other, the domain never imports what surrounds it, and shared code
does not name a system. The names it may still use are listed below, each with its reason; a
listed name that is no longer used fails too, so the list only gets shorter.
"""

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[2] / "app"
SYSTEMS = tuple(
    sorted(
        p.parent.name for p in (APP / "domain").glob("*/__init__.py") if p.parent.name != "common"
    )
)
# where each system's own code lives, besides app/domain/<system>/
OWN = {s: (f"forms/{s}/", f"messages/{s}.py", f"services/rads/{s}.py") for s in SYSTEMS}
# system names, and the organs that give one away
NAMES = re.compile("|".join([*SYSTEMS, "lung", "thyroid"]))

ANY = "*"
V1 = "v1 API schemas and the keys of stored reports; renaming them breaks saved cases"
VOICE = "voice profiles tune the TI-RADS rule vocabulary, the only one read by rules"
WIRING = "wiring: builds the TI-RADS system from this deployment's settings"
ALLOWED: dict[str, tuple[str, set[str]]] = {
    "services/rads/registry.py": ("the one place that maps a form to its system", {ANY}),
    "schemas/extraction.py": (V1, {ANY}),
    "schemas/lungrads.py": (V1, {ANY}),
    "schemas/assessment.py": (V1, {"TiradsAssessment"}),
    "schemas/reports.py": (
        V1,
        {
            "app.domain.lungrads.template",
            "app.schemas.lungrads",
            "LungReportTemplate",
            "TiradsExtraction",
            "LungExtraction",
            "LungRadsView",
            "NoduleLungRads",
            "TIRADS_FORM_ID",
            "TIRADS_FORM_VERSION",
            "lungrads",
            "lungrads_extraction",
            "lung_template_snapshot",
            "personal_thyroid_cancer",
            "family_thyroid_cancer",
            "thyroid_diseases",
        },
    ),
    "schemas/templates.py": (
        V1,
        {
            "app.domain.lungrads.template",
            "LungReportTemplate",
            "LungTemplateBlock",
            "LungTemplateKind",
            "LungTemplateWrite",
            "TIRADS_FORM_ID",
            "LUNGRADS_FORM_ID",
            "LUNGRADS_2026_FORM_ID",
            "lung",
        },
    ),
    "schemas/forms.py": (
        "ids of the forms, stored with every report",
        {
            "TIRADS_FORM_ID",
            "TIRADS_FORM_VERSION",
            "LUNGRADS_FORM_ID",
            "LUNGRADS_2026_FORM_ID",
        },
    ),
    "forms/__init__.py": (
        "re-exports the form ids; TI-RADS is what a deployment without V2R_FORMS offers",
        {"TIRADS_FORM_ID", "TIRADS_FORM_VERSION", "LUNGRADS_FORM_ID", "LUNGRADS_2026_FORM_ID"},
    ),
    "forms/ontology.py": ("a key written in the Lung-RADS pack", {"lung_rads_input"}),
    "services/rads/base.py": (
        V1,
        {
            "app.domain.tirads.dictation.lexicon",
            "TiradsExtraction",
            "lungrads_extraction",
            "lung_template_snapshot",
        },
    ),
    "services/reports/service.py": (
        WIRING,
        {
            "app.domain.tirads.rules",
            "TiradsRules",
            "tirads_rules",
            "tirads_prompt_version",
            "tirads_templates",
            "tirads_extractor",
        },
    ),
    "services/reports/__init__.py": (
        "names the evaluation scripts import from here",
        {"app.domain.tirads.contract", "app.services.rads.tirads"},
    ),
    "services/reports/templates.py": (
        "V2R_TEMPLATES_DIR holds TI-RADS templates",
        {"app.forms.tirads"},
    ),
    "services/reports/derivation.py": (VOICE, {"app.domain.tirads.dictation.lexicon"}),
    "services/interfaces.py": (VOICE, {"app.domain.tirads.dictation.lexicon"}),
    "services/voice_profiles.py": (
        VOICE,
        {"app.domain.tirads.dictation.lexicon", "app.domain.tirads.dictation.voice"},
    ),
    "services/enrollment.py": (VOICE, {"app.domain.tirads.dictation.enrollment"}),
    "api/v1/voice_enrollment.py": (VOICE, {"app.domain.tirads.dictation.enrollment"}),
    "services/seed.py": ("fictional demo cases", {ANY}),
    "core/config.py": ("default form and data paths of a deployment", {ANY}),
    "main.py": (WIRING, {"tirads_prompt_version"}),
    "adapters/asr/biasing.py": ("ASR hotwords are the thyroid vocabulary", {ANY}),
    "adapters/slm/openai_compat.py": (
        "schema name sent when a schema has no id",
        {"tirads_extraction"},
    ),
    "domain/common/text.py": ('the spoken word "tirads" is one token', {ANY}),
    "messages/vi.py": (
        "wording physicians already see; changing it is a clinical decision",
        {"NOT_SCORED_TEXT", "view_frozen"},
    ),
}


def _files() -> list[str]:
    return sorted(p.relative_to(APP).as_posix() for p in APP.rglob("*.py"))


def owner(file: str) -> str | None:
    """The system a file belongs to; None = shared code."""
    for system in SYSTEMS:
        if file.startswith((f"domain/{system}/", *OWN[system])):
            return system
    return None


def imports(tree: ast.AST) -> set[str]:
    """Every module a file imports, also inside functions."""
    out: set[str] = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            out |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            assert n.level == 0, "relative import"
            out |= {n.module or "", *(f"{n.module}.{a.name}" for a in n.names)}
    return out


def import_faults(file: str, tree: ast.AST) -> list[str]:
    """Imports that cross a boundary."""
    mine, out = owner(file), []
    for module in sorted(imports(tree)):
        path = module.removeprefix("app.").replace(".", "/")
        theirs = owner(path + "/") or owner(path + ".py")
        if mine and theirs and theirs != mine:
            out.append(f"{file}: {mine} imports {module} of {theirs}")
        if file.startswith("domain/") and re.match(r"app\.(services|adapters|api)\b", module):
            out.append(f"{file}: the domain imports {module}")
        if file.startswith("domain/common/") and theirs:
            out.append(f"{file}: domain/common imports {module} of {theirs}")
    return out


def _docstrings(tree: ast.AST) -> set[int]:
    return {
        id(n.value)
        for n in ast.walk(tree)
        if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant)
    }


def _words(tree: ast.AST) -> Iterator[tuple[str, str]]:
    """(name to list, text to search) of every identifier and string in the code."""
    docs = _docstrings(tree)
    holder: dict[int, str] = {}  # a long text is listed by the constant or key that holds it
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name):
            holder[id(n.value)] = n.targets[0].id
        elif isinstance(n, ast.Dict):
            for k, v in zip(n.keys, n.values, strict=True):
                if isinstance(k, ast.Constant):
                    holder[id(v)] = str(k.value)
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            for a in n.names:
                yield a.name, a.name
        elif isinstance(n, ast.ImportFrom):
            yield n.module or "", n.module or ""
            for a in n.names:
                yield a.name, a.name
        elif isinstance(n, ast.Name):
            yield n.id, n.id
        elif isinstance(n, ast.Attribute):
            yield n.attr, n.attr
        elif isinstance(n, ast.arg) or (isinstance(n, ast.keyword) and n.arg):
            yield str(n.arg), str(n.arg)
        elif isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            yield n.name, n.name
        elif isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            yield holder.get(id(n), n.value), n.value


def named_systems(tree: ast.AST) -> set[str]:
    """What names a system in a file: identifiers, modules, strings (not comments)."""
    return {
        name for name, text in _words(tree) if NAMES.search(re.sub(r"[\s_-]", "", text.lower()))
    }


def name_faults(file: str, tree: ast.AST) -> set[str]:
    """Systems named by shared code beyond what ``ALLOWED`` grants the file."""
    if owner(file) is not None:
        return set()
    allowed = ALLOWED.get(file, ("", set()))[1]
    return set() if ANY in allowed else named_systems(tree) - allowed


def _tree(file: str) -> ast.AST:
    return ast.parse((APP / file).read_text(encoding="utf-8"))


def test_the_systems_are_the_folders_of_the_domain() -> None:
    assert SYSTEMS == ("birads", "lirads", "lungrads", "orads", "pirads", "tirads")


@pytest.mark.parametrize("file", _files())
def test_imports_stay_inside_their_layer_and_system(file: str) -> None:
    assert import_faults(file, _tree(file)) == []


@pytest.mark.parametrize("file", _files())
def test_shared_code_names_no_system(file: str) -> None:
    found = name_faults(file, _tree(file))
    assert not found, f"{file} names a system: {sorted(found)}; ask services/rads instead"


@pytest.mark.parametrize("file", sorted(ALLOWED))
def test_every_exception_is_still_needed(file: str) -> None:
    allowed = ALLOWED[file][1]
    named = named_systems(_tree(file))
    assert named, f"{file} names no system any more: remove its entry"
    assert allowed - {ANY} <= named, "remove what is no longer used"


@pytest.mark.parametrize(
    ("file", "code"),
    [
        ("domain/lungrads/x.py", "from app.domain.tirads.scoring import assess"),
        ("domain/lungrads/x.py", "def f():\n    from app.messages.tirads import MSG"),
        ("services/rads/tirads.py", "import app.domain.lungrads.rules"),
        ("domain/tirads/x.py", "from app.services.slm import SlmRunner"),
        ("domain/common/x.py", "from app.adapters.asr import fake"),
        ("domain/common/x.py", "from app.forms.tirads import get_ontology"),
    ],
)
def test_a_crossing_import_is_caught(file: str, code: str) -> None:
    assert import_faults(file, ast.parse(code))


@pytest.mark.parametrize(
    "code",
    [
        'if report.form_id == "lungrads-2022": pass',
        "if report.form_id == LUNGRADS_FORM_ID: pass",
        "lung_nodules = []",
        'x = {"Lung-RADS": 1}',
        "view.lungrads",
    ],
)
def test_a_system_named_in_shared_code_is_caught(code: str) -> None:
    # service.py has an entry in ALLOWED: it grants those names only
    assert name_faults("services/reports/service.py", ast.parse(code))
