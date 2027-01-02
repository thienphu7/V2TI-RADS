"""The evaluation cases of every form made from a pack: right, and able to tell readers apart."""

import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "eval" / "packs"))

import pack_run  # noqa: E402
import pack_score  # noqa: E402

from app.domain.common.fields import is_valid_value  # noqa: E402

CORRECTIONS = ("nhầm", "à không", "sửa")
FORMS = sorted(path.stem for path in pack_run.DATA.glob("*.jsonl"))


@pytest.fixture(params=FORMS)
def form(request: pytest.FixtureRequest) -> str:
    return str(request.param)


@pytest.fixture
def cases(form: str) -> list[dict[str, Any]]:
    return pack_score.load_cases(pack_run.DATA / f"{form}.jsonl")


@pytest.fixture
def app(form: str) -> Iterator[pack_score.AppReading]:
    made = pack_score.AppReading(form, ROOT / "data/forms")
    yield made
    made.close()


def test_every_new_system_has_cases() -> None:
    assert {f.split("-")[0] for f in FORMS} == {"birads", "lirads", "orads", "pirads"}


def test_a_perfect_reader_gets_every_case_right(
    app: pack_score.AppReading, cases: list[dict[str, Any]]
) -> None:
    assert pack_run.check(app, cases) == []


def test_what_is_denied_or_free_names_a_value_the_case_could_hold(
    app: pack_score.AppReading, cases: list[dict[str, Any]]
) -> None:
    """A wrong path would never count, and nobody would notice."""
    for case in cases:
        gold = pack_score.flat(case["gold"])
        for row in case["denied"]:
            path, value, said = row["path"], row["value"], gold.get(row["path"])
            # one of the values of a field that takes several
            known = (is_valid_value(path, v, app.system.registry) for v in (value, [value]))
            assert any(known), (case["id"], path)
            assert value != said and not (isinstance(said, list) and value in said), case["id"]
        for path in [*case["free"], *(row["path"] for row in case["denied"])]:
            if path.startswith("nodules."):
                assert int(path.split(".")[1]) < len(case["gold"]["nodules"]), (case["id"], path)
        assert not set(case["free"]) & set(gold), case["id"]


def test_each_split_can_measure_what_goes_wrong(cases: list[dict[str, Any]]) -> None:
    assert len({case["id"] for case in cases}) == len(cases)
    for split, least in (("dev", 5), ("test", 10)):
        rows = [case for case in cases if case["split"] == split]
        assert len(rows) >= least
        assert any(case["denied"] for case in rows), split
        assert any(len(case["gold"]["nodules"]) > 1 for case in rows), split
        assert any(" cm" in case["input"] for case in rows), split
        assert any(w in case["input"] for case in rows for w in CORRECTIONS), split
