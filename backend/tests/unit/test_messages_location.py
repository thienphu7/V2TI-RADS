"""Physician-facing text lives in app/messages/ (CONVENTIONS §4), never inline in logic.

Vietnamese string literals are allowed only in the files below, whose Vietnamese is not a
message: dictation vocabulary the parser matches, report wording the renderer composes,
fictional demo data, SLM prompts and schema descriptions, and fake adapter output.
"""

import ast
import re
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "app"
ALLOWED = {
    "messages/vi.py",
    "messages/tirads.py",
    "messages/lungrads.py",
    "messages/pirads.py",
    "messages/birads.py",
    "messages/orads.py",
    "messages/lirads.py",
    "messages/pack.py",
    # the consent notice the physician reads (ADR 0009), versioned on its own
    "messages/consent.py",
    # what the physician says: patterns and vocabulary matched in the transcript
    "adapters/asr/biasing.py",
    "domain/common/commands.py",
    "domain/tirads/dictation/lexicon.py",
    "domain/common/negation.py",
    "domain/common/pack_checks.py",
    "forms/keyterms.py",
    "domain/common/text.py",
    "domain/tirads/dictation/extraction.py",
    # a date as the physician says it, in the value of one field
    "domain/common/dates.py",
    # the enrollment reading: dictation wording a physician reads aloud once
    "domain/tirads/dictation/enrollment.py",
    # the report body itself (sections, sentence fragments), reviewed as clinical wording
    "domain/tirads/render.py",
    "domain/lungrads/render.py",
    # SLM request and generated schema text (CONVENTIONS §1: prompts are Vietnamese)
    "forms/tirads/artifacts.py",
    "forms/tirads/prompt.py",
    "forms/extraction.py",
    "forms/request.py",
    # fictional demo patients, cases and order defaults
    "services/seed.py",
    "schemas/reports.py",
    "adapters/asr/fake.py",
}
VIETNAMESE = re.compile(
    "[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]", re.IGNORECASE
)


def _docstrings(tree: ast.AST) -> set[int]:
    nodes = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
    return {
        id(n.body[0].value)  # type: ignore[attr-defined]
        for n in ast.walk(tree)
        if isinstance(n, nodes) and ast.get_docstring(n, clean=False) is not None
    }


def _inline_vietnamese(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = _docstrings(tree)
    return [
        f"{path.relative_to(APP).as_posix()}:{n.lineno}: {n.value[:60]!r}"
        for n in ast.walk(tree)
        if isinstance(n, ast.Constant)
        and isinstance(n.value, str)
        and id(n) not in docs
        and VIETNAMESE.search(n.value)
    ]


def test_physician_text_is_only_in_messages() -> None:
    found = [
        hit
        for path in sorted(APP.rglob("*.py"))
        if path.relative_to(APP).as_posix() not in ALLOWED
        for hit in _inline_vietnamese(path)
    ]
    assert found == [], "move these to app/messages/:\n" + "\n".join(found)


def test_allowed_files_exist() -> None:
    assert sorted(p for p in ALLOWED if not (APP / p).is_file()) == []
