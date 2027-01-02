"""Check the cases of a form, or score recorded answers. No model is called here.

  python eval/packs/pack_run.py --form pirads-2-1                       # check the cases
  python eval/packs/pack_run.py --form pirads-2-1 --answers out.jsonl   # score {"id", "answer"}

Checking sends the answer of a reader that makes no mistake through the app: every case must then
give its expected category, so a wrong case or a wrong table shows before any paid run. Cases are
synthetic, one JSON object per line in ``data/<form_id>.jsonl``:

  {"id", "split", "exam_date", "input", "gold": {"fields", "nodules"}, "free", "denied",
   "expect": {"category", "lesions", "why", "depends_on"}}

``why`` is worked out by hand from the standard, never copied from the app. Cases that wait for a
physician name the question in ``depends_on`` and are counted apart.
"""

import argparse
import json
import sys
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "lungrads"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lung_score import boot_ratio, wilson
from pack_score import (
    FORMS,
    AppReading,
    Score,
    Values,
    answer_of,
    compared,
    faults,
    load_cases,
    totals,
)

DATA = Path(__file__).resolve().parent / "data"


def check(app: AppReading, cases: list[Values]) -> list[str]:
    """What is wrong with the cases, or with the table they are checked against."""
    version = app.system.ontology.extraction_schema_version
    found = []
    for case in cases:
        bad = faults(case, app.system)
        if not bad:
            reading = app.read(case, answer_of(case, version))
            expect = case["expect"]
            if reading.category != expect["category"]:
                bad.append(f"category {reading.category}, expected {expect['category']}")
            lesions = expect.get("lesions")
            if lesions is not None and list(reading.lesions) != lesions:
                bad.append(f"lesions {list(reading.lesions)}, expected {lesions}")
            if edits := app.score(case, reading).edits:
                bad.append(f"{edits} values are not read back as they were written")
        found += [f"{case['id']}: {text}" for text in bad]
    return found


def report(app: AppReading, cases: list[Values], answer: Callable[[Values], str | None]) -> Any:
    """Every measure over the cases, with a 95 % interval for the two rates."""
    scores: list[Score] = []
    exam: Counter[str] = Counter()
    waiting: Counter[str] = Counter()
    for case in cases:
        reading = app.read(case, answer(case))
        scores.append(app.score(case, reading))
        outcome = compared(app.system, case["expect"]["category"], reading.category)
        (waiting if case["expect"].get("depends_on") else exam)[outcome] += 1
    pairs = [(float(s.edits), float(s.filled)) for s in scores]
    low, high = boot_ratio(pairs)
    edits, filled = sum(s.edits for s in scores), sum(s.filled for s in scores)
    return {
        "form": app.system.form_id,
        "cases": len(cases),
        "edit_rate": round(edits / max(filled, 1), 4),
        "edit_rate_95": [round(low, 4), round(high, 4)],
        "values": totals(scores),
        "category": dict(exam),
        "category_right_95": [round(x, 4) for x in wilson(exam["right"], exam.total())],
        "category_waiting_for_a_physician": dict(waiting),
    }


def main(argv: list[str] | None = None, forms_dir: Path = FORMS) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--form", required=True)
    parser.add_argument("--cases", type=Path, help="default: data/<form>.jsonl")
    parser.add_argument("--split", choices=("dev", "test"))
    parser.add_argument("--answers", type=Path, help="recorded answers to score")
    args = parser.parse_args(argv)
    cases = load_cases(args.cases or DATA / f"{args.form}.jsonl", args.split)
    if not cases:
        print("no cases")
        return 1
    app = AppReading(args.form, forms_dir)
    try:
        if found := check(app, cases):
            print("\n".join(found))
            return 1
        if args.answers is None:
            print(f"{len(cases)} cases are right")
            return 0
        rows = [json.loads(x) for x in args.answers.read_text("utf-8").splitlines() if x.strip()]
        given = {r["id"]: json.dumps(r["answer"]) if r["answer"] else None for r in rows}
        if missing := [c["id"] for c in cases if c["id"] not in given]:
            print(f"no answer recorded for: {', '.join(missing)}")
            return 1
        print(json.dumps(report(app, cases, lambda c: given[c["id"]]), indent=2))
        return 0
    finally:
        app.close()


if __name__ == "__main__":
    sys.exit(main())
