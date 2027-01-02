"""The evaluation shared by the forms of a pack (eval/packs), on the made-up form of the tests."""

import json
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "eval" / "packs"))

import pack_run  # noqa: E402
import pack_score  # noqa: E402

from app.forms import pack_ontology  # noqa: E402
from app.services.rads import registry  # noqa: E402
from tests.contract.fake_rads import FAKE_FORM_ID, FakeSystem  # noqa: E402

FAKE_PACK = ROOT / "backend/tests/fixtures/forms" / FAKE_FORM_ID
CASE: dict[str, Any] = {
    "id": "F-1",
    "split": "dev",
    "exam_date": "2026-12-15",
    "input": "Lesion 12 mm, worrying.\nLesion 5 mm, harmless.\nNormal organ, no lesion.",
    "gold": {
        "fields": {"organ.status": "normal", "organ.lesion": "none"},
        "nodules": [
            {"size": {"long_mm": 12}, "risk": "high"},
            {"size": {"long_mm": 5}, "risk": "low"},
        ],
    },
    "denied": [{"path": "organ.status", "value": "swollen"}],
    "expect": {"category": "2", "lesions": ["2", "1"], "why": "one high risk"},
}


@pytest.fixture
def forms(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The made-up pack beside the TI-RADS one, which the app always loads."""
    root = tmp_path / "forms"
    shutil.copytree(ROOT / "data/forms/tirads-acr-2017", root / "tirads-acr-2017")
    shutil.copytree(FAKE_PACK, root / FAKE_FORM_ID)
    factories = {**registry.FACTORIES, FAKE_FORM_ID: lambda c: FakeSystem(root, FAKE_FORM_ID)}
    monkeypatch.setattr(registry, "FACTORIES", factories)
    return root


@pytest.fixture
def app(forms: Path) -> Iterator[pack_score.AppReading]:
    made = pack_score.AppReading(FAKE_FORM_ID, forms)
    yield made
    made.close()


def answer(**changed: Any) -> str:
    gold = {**CASE["gold"], **changed}
    return pack_score.answer_of({**CASE, "gold": gold}, "0.1")


def test_a_reader_without_mistakes_gets_every_case_right(app: pack_score.AppReading) -> None:
    assert pack_run.check(app, [CASE]) == []


def test_a_wrong_case_is_found_before_any_run(app: pack_score.AppReading) -> None:
    def found(**changed: Any) -> str:
        return " ".join(pack_run.check(app, [{**CASE, **changed}]))

    expect = CASE["expect"]
    assert "category 2, expected 1" in found(expect={**expect, "category": "1"})
    assert "expected ['1', '1']" in found(expect={**expect, "lesions": ["1", "1"]})
    assert "no reasoning" in found(expect={**expect, "why": ""})
    assert "organ.status does not accept 'x'" in found(
        gold={"fields": {"organ.status": "x"}, "nodules": []}
    )


def test_each_kind_of_mistake_is_counted(app: pack_score.AppReading) -> None:
    lesions = CASE["gold"]["nodules"]
    swollen = answer(fields={"organ.status": "swollen", "exam.quality": "good"})
    s = app.score(CASE, app.read(CASE, swollen))
    assert (s.wrong, s.missed, s.invented) == (["organ.status"], ["organ.lesion"], ["exam.quality"])
    assert s.flipped == ["organ.status"]
    one = app.score(CASE, app.read(CASE, answer(nodules=lesions[:1])))
    assert (one.nodules_missed, one.missed) == (1, ["nodules.1.size", "nodules.1.risk"])
    swapped = [{**lesions[0], "risk": "low"}, {**lesions[1], "risk": "high"}]
    other = app.score(CASE, app.read(CASE, answer(nodules=swapped)))
    assert other.misplaced == ["nodules.0.risk", "nodules.1.risk"]


def test_without_an_answer_every_value_is_missed(app: pack_score.AppReading) -> None:
    s = app.score(CASE, app.read(CASE, None))
    assert (len(s.missed), s.nodules_missed, s.edits) == (6, 2, 6)


def test_a_lower_category_is_told_from_a_higher_one(app: pack_score.AppReading) -> None:
    pairs = [("2", "2"), ("2", "1"), ("1", "2"), ("1", None), (None, "1"), (None, None)]
    outcomes = [pack_score.compared(app.system, *pair) for pair in pairs]
    assert outcomes == ["right", "under", "over", "none", "over", "right"]


def test_values_are_compared_as_the_form_has_them() -> None:
    onto, _ = pack_ontology(ROOT / "data/forms", "pirads-2-1")
    judge = pack_score.judge_of(onto)
    three = {"ap_mm": 40, "ml_mm": 50, "si_mm": 45}
    assert judge.same("x", three, {**three, "ml_mm": 50.01})
    assert not judge.same("x", three, {**three, "si_mm": 54})  # every axis, not long and short only
    assert not judge.same("x", True, 1)
    text = "exam.clinical_diagnosis"
    assert judge.same(text, "2026-12-01", "ngày 1/12/2026")
    assert not judge.same(text, "2026-12-01", "2/12/2026")
    assert judge.same(text, "tăng PSA", "Theo dõi tăng PSA")


def test_recorded_answers_are_scored_and_all_must_be_there(
    forms: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    waiting = {**CASE, "id": "F-2", "expect": {**CASE["expect"], "depends_on": ["Q-1"]}}
    cases, answers = tmp_path / "cases.jsonl", tmp_path / "answers.jsonl"
    cases.write_text("\n".join(json.dumps(c) for c in (CASE, waiting)), "utf-8")
    rows = [{"id": "F-1", "answer": json.loads(answer())}, {"id": "F-2", "answer": None}]
    args = ["--form", FAKE_FORM_ID, "--cases", str(cases)]
    assert pack_run.main(args, forms) == 0
    answers.write_text(json.dumps(rows[0]), "utf-8")
    assert pack_run.main([*args, "--answers", str(answers)], forms) == 1
    assert "F-2" in capsys.readouterr().out
    answers.write_text("\n".join(map(json.dumps, rows)), "utf-8")
    assert pack_run.main([*args, "--answers", str(answers)], forms) == 0
    out = json.loads(capsys.readouterr().out)
    assert (out["cases"], out["edit_rate"], out["category"]) == (2, 0.5, {"right": 1})
    assert sum(out["category_waiting_for_a_physician"].values()) == 1


def test_a_form_without_a_system_from_its_pack_is_refused() -> None:
    with pytest.raises(ValueError, match="no system made from its pack"):
        pack_score.AppReading("lungrads-2022")
