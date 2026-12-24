"""The Lung-RADS evaluation measures what it claims (eval/lungrads), and cannot overspend.

The scores decide whether a prompt replaces another, so a scorer that misses a swapped nodule or
a negation turned around is a wrong number. The budget is a hard limit set by the owner.
"""

import copy
import json
import re
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "eval" / "lungrads"))

import lung_budget  # noqa: E402
import lung_cases  # noqa: E402
import lung_run  # noqa: E402
import lung_score  # noqa: E402

from app.forms import pack_ontology  # noqa: E402
from app.forms.extraction import asked_fields  # noqa: E402
from app.services.slm import slm_input  # noqa: E402

FILE = ROOT / "eval/lungrads/data/cases.jsonl"
CASES = [json.loads(x) for x in FILE.read_text("utf-8").splitlines()]
BY_ID = {c["id"]: c for c in CASES}
ONTO, _ = pack_ontology(ROOT / "data" / "forms", "lungrads-2022")
CODES = {"0", "1", "2", "3", "4A", "4B", None}


# -- data ------------------------------------------------------------------------------------------


def test_the_file_is_what_the_source_builds() -> None:
    assert lung_cases.build() == CASES


def test_there_are_20_prompt_cases_and_100_test_cases_and_no_text_is_in_both() -> None:
    assert Counter(c["split"] for c in CASES) == {"dev": 20, "test": 100}
    assert len({c["id"] for c in CASES}) == len({c["input"] for c in CASES}) == 120


def test_every_gold_value_is_one_the_form_accepts() -> None:
    exam, nodule = asked_fields(ONTO)
    for c in CASES:
        for path, value in lung_score.flat(c["gold"]).items():
            parts = path.split(".")
            key = f"nodule.{parts[2]}" if parts[0] == "nodules" else path
            assert (parts[2] in nodule) if parts[0] == "nodules" else (path in exam), path
            options = ONTO.values_of(key)
            if options:
                assert set(value if isinstance(value, list) else [value]) <= set(options), path


def test_every_expected_category_has_a_reason_and_a_source_row() -> None:
    for c in CASES:
        old, new = c["expect"]["v2022"], c["expect"]["v2026"]
        assert old["category"] in CODES and old["why"]
        assert new["why"] and set(new["categories"] or []) <= CODES
        for tag in (*old["depends_on"], *new["depends_on"]):
            assert re.fullmatch(r"P-[1-7]", tag)
        # two answers only where a physician's question decides between them
        assert len(new["categories"] or []) < 2 or new["depends_on"]


def test_a_mean_diameter_named_in_a_reason_is_the_mean_of_the_dictated_axes() -> None:
    checked = 0
    for c in CASES:
        means = {
            round((n["size"]["long_mm"] + n["size"].get("short_mm", n["size"]["long_mm"])) / 2, 1)
            for n in c["gold"]["nodules"]
            if "size" in n
        } | {n["mean_diameter_mm"] for n in c["gold"]["nodules"] if "mean_diameter_mm" in n}
        for m in re.findall(r"mean (\d+(?:\.\d+)?)", c["expect"]["v2022"]["why"]):
            assert float(m) in means, c["id"]
            checked += 1
    assert checked >= 50


def test_the_set_covers_what_the_design_asks_for() -> None:
    test = [c for c in CASES if c["split"] == "test"]
    assert {c["expect"]["v2022"]["category"] for c in test} == CODES
    assert {min(len(c["gold"]["nodules"]), 2) for c in test} == {0, 1, 2}
    tags = Counter(t for c in test for t in c["tags"])
    wanted = [
        "follow-up",
        "cyst",
        "airway",
        "known-cancer",
        "correction",
        "negation",
        "t-word",
        "multiple",
        "S",
    ]
    assert all(tags[t] >= 3 for t in wanted), tags


# -- scorer ----------------------------------------------------------------------------------------


def _perfect(case: dict) -> tuple[dict, list[dict]]:
    gold = copy.deepcopy(case["gold"])
    return gold["fields"], gold["nodules"]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_the_gold_answer_scores_without_an_error(case: dict) -> None:
    s = lung_score.score(case, *_perfect(case))
    assert (s.wrong, s.missed, s.invented) == ([], [], [])
    assert not (s.flipped or s.lost or s.misplaced)
    assert s.right


def _two_nodules() -> dict:
    return next(c for c in CASES if len(c["gold"]["nodules"]) == 2 and c["split"] == "dev")


def test_wrong_missed_and_invented_values_are_told_apart() -> None:
    case = BY_ID["LRD-01"]
    fields, nodules = _perfect(case)
    nodules[0]["lobe"] = "left_lower"
    del nodules[0]["attenuation"]
    fields["exam.pack_years"] = 30
    s = lung_score.score(case, fields, nodules)
    assert s.wrong == ["nodules.0.lobe"]
    assert s.missed == ["nodules.0.attenuation"]
    assert s.invented == ["exam.pack_years"]


def test_a_nodule_read_in_another_order_is_still_the_same_nodule() -> None:
    case = _two_nodules()
    fields, nodules = _perfect(case)
    s = lung_score.score(case, fields, nodules[::-1])
    assert not (s.wrong or s.missed or s.invented or s.misplaced)


def test_a_value_on_the_wrong_nodule_is_counted_as_misplaced() -> None:
    case = _two_nodules()
    fields, nodules = _perfect(case)
    a, b = nodules
    a["lobe"], b["lobe"] = b["lobe"], a["lobe"]
    s = lung_score.score(case, fields, nodules)
    assert sorted(s.misplaced) == ["nodules.0.lobe", "nodules.1.lobe"]


def test_a_missing_and_an_invented_nodule_count_every_value() -> None:
    case = _two_nodules()
    fields, nodules = _perfect(case)
    one = lung_score.score(case, fields, nodules[:1])
    assert len(one.missed) == len(nodules[1]) and one.nodules_missed == 1
    three = lung_score.score(case, fields, [*nodules, {"lobe": "lingula"}])
    assert three.nodules_invented == 1 and three.invented == ["nodules.+0.lobe"]


def _denied(path: str) -> dict:
    return next(c for c in CASES if any(d["path"] == path for d in c["denied"]))


def test_a_finding_the_physician_denied_is_a_negation_turned_around() -> None:
    case = _denied("pleura.findings")
    fields, nodules = _perfect(case)
    fields["pleura.findings"] = ["effusion"]
    assert lung_score.score(case, fields, nodules).flipped == ["pleura.findings"]


def test_an_abnormal_finding_read_as_normal_is_lost_and_flipped() -> None:
    case = next(c for c in CASES if c["gold"]["fields"].get("coronary.calcification") == "severe")
    fields, nodules = _perfect(case)
    fields["coronary.calcification"] = "none"
    s = lung_score.score(case, fields, nodules)
    assert s.flipped == s.lost == ["coronary.calcification"]
    del fields["coronary.calcification"]
    s = lung_score.score(case, fields, nodules)
    assert s.lost == ["coronary.calcification"] and not s.flipped


@pytest.mark.parametrize("text", ["12/6/2025", "2025-06-12", "ngày 12 tháng 6 năm 2025"])
def test_a_date_is_right_in_any_spelling(text: str) -> None:
    assert lung_score.same("exam.comparison_date", "2025-06-12", text)
    assert not lung_score.same("exam.comparison_date", "2025-06-13", text)


def test_intervals_hold_the_rate_and_shrink_with_more_cases() -> None:
    lo, hi = lung_score.wilson(0, 100)
    assert lo == 0 and 0.03 < hi < 0.04
    few = lung_score.boot_ratio([(1, 10), (0, 10)] * 5)
    many = lung_score.boot_ratio([(1, 10), (0, 10)] * 100)
    assert few[0] <= 0.05 <= few[1] and many[1] - many[0] < few[1] - few[0]


def test_the_answer_goes_through_the_app_to_a_category_and_its_reminders() -> None:
    case = BY_ID["LRD-01"]
    app = lung_score.AppReading()
    try:
        out = app.read(case, lung_score.answer_of(case))
        assert out.category == case["expect"]["v2022"]["category"]
        fields, nodules = out.fields, out.nodules
        assert not lung_score.score(case, fields, nodules).wrong
        silent = app.read(case, None)  # the LLM gave no answer
        assert not (silent.fields or silent.nodules or silent.complete) and silent.reminders
    finally:
        app.close()


# -- budget ----------------------------------------------------------------------------------------


def test_the_cost_of_a_call_follows_the_price_list() -> None:
    prices = {"vnd_per_usd": 26200, "llm": {"m": {"in": 0.1, "cached_in": 0.01, "out": 0.5}}}
    vnd = lung_budget.cost_vnd("m", 10_000, 4_000, 1_000, prices)
    assert vnd == pytest.approx((6_000 * 0.1 + 4_000 * 0.01 + 1_000 * 0.5) / 1e6 * 26200)


def test_the_ledger_stops_before_the_limit_and_survives_a_restart(tmp_path: Path) -> None:
    ledger = lung_budget.Ledger(tmp_path / "ledger.jsonl", limit_vnd=100)
    entry = ledger.reserve(60)
    ledger.settle(entry, 50, run="r", calls=1, prompt=10, cached=0, output=5)
    again = lung_budget.Ledger(tmp_path / "ledger.jsonl", limit_vnd=100)
    assert again.spent_vnd == 50
    with pytest.raises(lung_budget.BudgetError):
        again.reserve(51)
    again.reserve(30)
    with pytest.raises(lung_budget.BudgetError):  # calls under way count too
        again.reserve(30)


def test_existing_receipts_are_imported_once_and_count_against_the_cap(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    path.write_text('{"vnd":49000,"calls":1}\n', encoding="utf-8")
    ledger = lung_budget.Ledger(path)
    with pytest.raises(lung_budget.BudgetError):
        ledger.reserve(1001)
    entry = ledger.reserve(1000)
    ledger.settle(entry, 500, calls=1)
    restarted = lung_budget.Ledger(path)
    assert restarted.spent_vnd == 49_500
    assert len(restarted.rows) == 2


def test_no_setting_can_raise_the_limit_over_the_owners(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="50,000"):
        lung_budget.Ledger(tmp_path / "ledger.jsonl", limit_vnd=50_001)


def test_paid_calls_in_separate_processes_share_one_cap(tmp_path: Path) -> None:
    path = tmp_path / "ledger.jsonl"
    ledger = lung_budget.Ledger(path)
    ledger.reserve(30_000)
    reserve_again = (
        "import sys; from pathlib import Path; "
        "from lung_budget import Ledger; Ledger(Path(sys.argv[1])).reserve(30_000)"
    )
    result = subprocess.run(
        [sys.executable, "-c", reserve_again, str(path)],
        cwd=ROOT / "eval/lungrads",
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert result.returncode != 0 and "BudgetError" in result.stderr


RACER = """
import sys, time
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from lung_budget import BudgetError, Ledger
folder, name = Path(sys.argv[2]), sys.argv[3]
ledger = Ledger(folder / "ledger.jsonl")
(folder / f"ready-{name}").touch()
while not (folder / "go").exists():
    time.sleep(0.001)
taken = 0
for _ in range(int(sys.argv[4])):
    try:
        ledger.reserve(float(sys.argv[5]))
        taken += 1
    except BudgetError:
        pass
print(taken)
"""


@pytest.mark.parametrize(
    ("processes", "tries", "vnd", "allowed"), [(2, 1, 30_000, 1), (4, 20, 1_000, 50)]
)
def test_processes_running_together_share_one_limit(
    tmp_path: Path, processes: int, tries: int, vnd: int, allowed: int
) -> None:
    """Each opens the ledger before any of them reserves, as two runs side by side do."""
    args = [sys.executable, "-c", RACER, str(ROOT / "eval/lungrads"), str(tmp_path)]
    runs = [
        subprocess.Popen([*args, str(i), str(tries), str(vnd)], stdout=subprocess.PIPE, text=True)
        for i in range(processes)
    ]
    try:
        until = time.monotonic() + 30
        while len(list(tmp_path.glob("ready-*"))) < processes:
            assert time.monotonic() < until, "the processes did not start"
            time.sleep(0.01)
        (tmp_path / "go").touch()
        taken = [int(r.communicate(timeout=60)[0]) for r in runs]
    finally:
        for r in runs:
            r.kill()
    assert sum(taken) == allowed
    # they ended without settling, as a stopped run does: what they held still counts
    left = lung_budget.OWNER_LIMIT_VND - allowed * vnd
    with pytest.raises(lung_budget.BudgetError):
        lung_budget.Ledger(tmp_path / "ledger.jsonl").reserve(left + 1)


def test_every_worktree_uses_the_same_ledger(tmp_path: Path) -> None:
    def git(*args: str, cwd: Path) -> None:
        who = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
        subprocess.run(["git", *who, *args], cwd=cwd, check=True, capture_output=True)

    main, other = tmp_path / "main", tmp_path / "other"
    main.mkdir()
    git("init", cwd=main)
    git("commit", "--allow-empty", "-m", "x", cwd=main)
    git("worktree", "add", str(other), cwd=main)
    assert lung_budget.shared_ledger(main) == lung_budget.shared_ledger(other)
    relative = Path("eval/results/lungrads/predictions")
    old = main / relative / "ledger.jsonl"
    old.parent.mkdir(parents=True)
    old.write_text('{"vnd":49000,"calls":1}\n', encoding="utf-8")
    assert lung_budget.old_worktree_ledgers(other, relative) == [old.resolve()]


def test_the_model_reads_the_dictation_as_the_app_prepares_it() -> None:
    lines = BY_ID["LRD-01"]["input"].splitlines()
    assert len(lines) > 1 and slm_input(lines)


# -- runner ----------------------------------------------------------------------------------------

PRICES = {"vnd_per_usd": 26200, "llm": {"m": {"in": 0.1, "cached_in": 0.01, "out": 0.5}}}


def _runner(tmp_path: Path, answers: list, limit: float = 1000) -> tuple[lung_run.Runner, list]:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        item = answers[min(len(seen), len(answers)) - 1]
        if isinstance(item, Exception):
            raise item
        if isinstance(item, int):
            return httpx.Response(item, json={"error": {"message": "busy"}})
        usage = {"prompt_tokens": 9000, "completion_tokens": 700}
        return httpx.Response(
            200, json={"choices": [{"message": {"content": item}}], "usage": usage}
        )

    runner = lung_run.Runner(
        model="m",
        effort="low",
        version="v1",
        key="sk-test",
        prices=PRICES,
        ledger=lung_budget.Ledger(tmp_path / "ledger.jsonl", limit),
        cache=tmp_path / "calls.jsonl",
        transport=httpx.MockTransport(handler),
        wait_s=0,
    )
    return runner, seen


def test_a_call_is_paid_once_and_read_from_the_cache_after(tmp_path: Path) -> None:
    case = BY_ID["LRD-01"]
    runner, seen = _runner(tmp_path, [lung_score.answer_of(case)])
    first = runner.ask(case, 0)
    assert first["answer"] and runner.ask(case, 0) == first and len(seen) == 1
    runner.ask(case, 1)  # a repeat is a call of its own
    assert len(seen) == 2
    again, unused = _runner(tmp_path, [500])
    assert again.ask(case, 0) == first and not unused
    assert again.ledger.spent_vnd == pytest.approx(2 * (9000 * 0.1 + 700 * 0.5) / 1e6 * 26200)
    text = (tmp_path / "calls.jsonl").read_text("utf-8") + json.dumps(again.ledger.rows)
    assert "sk-test" not in text


def test_an_invalid_answer_is_asked_again_once_like_the_app_does(tmp_path: Path) -> None:
    case = BY_ID["LRD-01"]
    runner, seen = _runner(tmp_path, ["{}", lung_score.answer_of(case)])
    assert runner.ask(case, 0)["answer"] and len(seen) == 2
    broken, seen = _runner(tmp_path / "b", ["{}"])
    out = broken.ask(case, 0)
    assert out["answer"] is None and len(seen) == 2 and len(broken.ledger.rows) == 2


def test_the_run_stops_before_the_limit(tmp_path: Path) -> None:
    runner, seen = _runner(tmp_path, [lung_score.answer_of(BY_ID["LRD-01"])], limit=5)
    with pytest.raises(lung_budget.BudgetError):
        runner.ask(BY_ID["LRD-01"], 0)
    assert not seen


def test_a_call_without_an_answer_is_booked_at_its_worst_case(tmp_path: Path) -> None:
    runner, _ = _runner(tmp_path, [httpx.ReadTimeout("slow")])
    with pytest.raises(httpx.ReadTimeout):
        runner.ask(BY_ID["LRD-01"], 0)
    assert runner.ledger.spent_vnd > 20  # it may have been billed


def test_a_retry_reserves_its_own_budget(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(lung_run.Runner, "worst_case_vnd", lambda self, body: 30)
    runner, seen = _runner(tmp_path, [500, lung_score.answer_of(BY_ID["LRD-01"])], limit=50)
    with pytest.raises(lung_budget.BudgetError):
        runner.ask(BY_ID["LRD-01"], 0)
    assert len(seen) == 1
    assert runner.ledger.spent_vnd == 30


def test_the_summary_counts_a_low_category_only_when_nothing_warns() -> None:
    case = next(c for c in CASES if c["expect"]["v2022"]["category"] == "4A")
    low = lung_score.Reading({}, [], "2", True, ())
    warned = lung_score.Reading({}, [], "2", True, ("LUNGRADS_INCOMPLETE",))
    high = lung_score.Reading({}, [], "4B", True, ())
    assert [lung_run.silently_low(case, r) for r in (low, warned, high)] == [True, False, False]


def test_no_prompt_example_comes_from_a_test_case() -> None:
    folder = ROOT / "data/forms"
    files = [*folder.glob("lungrads-*/prompts/extraction/*/few_shots.jsonl")]
    shots = [json.loads(x) for p in files for x in p.open("rb")]
    texts = {slm_input(c["input"].splitlines(), False, True) for c in CASES if c["split"] == "test"}
    assert len(files) == 4 and not {s["input"] for s in shots} & texts


def test_a_first_exam_said_so_has_its_kind_in_the_gold() -> None:
    for c in CASES:
        said = "Chụp lần đầu" in c["input"]
        assert (c["gold"]["fields"].get("exam.follow_up_type") == "baseline") is said, c["id"]


def test_v2026_is_scored_by_category_against_its_own_column() -> None:
    app = lung_score.AppReading("lungrads-2026")
    try:
        case = next(c for c in CASES if c["expect"]["v2026"]["categories"] == ["3"])
        reading = app.read(case, lung_score.answer_of(case))
    finally:
        app.close()
    assert reading.category == "3"
    open_ones = [c for c in CASES if c["expect"]["v2026"]["categories"] is None]
    assert open_ones and all(lung_run.wanted(c, "lungrads-2026") is None for c in open_ones)
    assert lung_run.wanted(case, "lungrads-2026") == {"3"}
    assert lung_run.wanted(case, "lungrads-2022") == {case["expect"]["v2022"]["category"]}
