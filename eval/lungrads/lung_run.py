"""Measure the Lung-RADS prompt with the app's own request, inside a fixed budget.

  python eval/lungrads/lung_run.py --estimate                       # tokens and VND, no call
  python eval/lungrads/lung_run.py --split dev --limit 10 --env-file <.env>
  python eval/lungrads/lung_run.py --split test --repeats 3 --env-file <.env>
  python eval/lungrads/lung_run.py --split test --repeats 3 --cached  # score again, no call

The request (prompt, few-shot, schema, options) is built by the app, and so is the text the model
reads (``slm_input``). Synthetic text only. Every call is cached by request, text and repeat, so a
rerun pays for new calls only. All runs of all worktrees share one ledger (``shared_ledger``; not in
git, its totals go into the dated result). ``--totals`` prints no score of a
single field or case: use it on the test cases while a prompt is still being written.
"""

import argparse
import hashlib
import json
import statistics
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import httpx
from dotenv import dotenv_values

sys.path.insert(0, str(Path(__file__).parent))

from lung_budget import (
    OWNER_LIMIT_VND,
    BudgetError,
    Ledger,
    cost_vnd,
    old_worktree_ledgers,
    shared_ledger,
)
from lung_score import (
    FORM_ID,
    FORMS,
    RANK,
    ROOT,
    AppReading,
    Reading,
    Score,
    answer_of,
    boot_ratio,
    field_key,
    percentile,
    score,
    wilson,
)

from app.adapters.slm.openai_compat import (
    adapt_body,
    answer_text,
    chat_body,
    provider_options,
)
from app.forms import pack_folder, pack_ontology
from app.forms.extraction import asked_fields, form_extraction_request
from app.schemas.lungrads import LungExtraction
from app.services.slm import slm_input

OPENAI = "https://api.openai.com/v1"
CASES = Path(__file__).parent / "data" / "cases.jsonl"
WORK = ROOT / "eval/results/lungrads/predictions"
PRICES = ROOT / "eval/e2e/prices.json"
Values = dict[str, Any]


class Runner:
    """Asks the model for one case at a time, or gives back what it answered before."""

    def __init__(
        self,
        model: str,
        effort: str,
        version: str,
        key: str,
        prices: Values,
        ledger: Ledger,
        cache: Path,
        transport: httpx.BaseTransport | None = None,
        wait_s: float = 5.0,
        form_id: str = FORM_ID,
    ) -> None:
        onto, _ = pack_ontology(FORMS, form_id)
        self.request = form_extraction_request(onto, pack_folder(FORMS, form_id), form_id, version)
        self.model, self.effort, self.prices, self.ledger = model, effort, prices, ledger
        self.options = provider_options(OPENAI, self.request.options)
        self._cache_path, self._wait_s = cache, wait_s
        self._lock = threading.Lock()
        self._refused: list[str] = []
        self.level_shorthand = False
        self.years = True
        self.cache: dict[str, Values] = {}
        if cache.exists():
            for line in cache.read_text("utf-8").splitlines():
                row = json.loads(line)
                self.cache[row["key"]] = row
        self._http = httpx.Client(
            base_url=OPENAI,
            headers={"Authorization": f"Bearer {key}"},
            timeout=180,
            transport=transport,
        )

    def text_of(self, case: Values) -> str:
        """The dictation as the app sends it for this form."""
        return slm_input(case["input"].splitlines(), self.level_shorthand, self.years)

    def key_of(self, case: Values, repeat: int) -> str:
        text = self.text_of(case)
        parts = [self.model, self.effort, self.request.version, text, repeat]
        return hashlib.sha256(json.dumps(parts).encode()).hexdigest()

    def worst_case_vnd(self, body: Values) -> float:
        """Conservatively estimate uncached input and the longest allowed answer."""
        # UTF-8 bytes plus room for provider framing and the structured output wrapper.
        input_tokens = len(json.dumps(body, ensure_ascii=False).encode("utf-8")) + 256
        limit = int(self.request.options["num_predict"])
        return cost_vnd(self.model, input_tokens, 0, limit, self.prices)

    def _attempt(
        self, body: Values, case_id: str, used: Counter[str]
    ) -> tuple[httpx.Response, float]:
        estimated = self.worst_case_vnd(body)
        entry = self.ledger.reserve(estimated)
        spent = estimated
        receipt: dict[str, int] = {"calls": 1}
        try:
            response = self._http.post("/chat/completions", json=body)
            if 400 <= response.status_code < 500 and response.status_code != 408:
                spent = 0.0  # the provider rejected the request
            elif response.is_success:
                usage = response.json().get("usage") or {}
                receipt.update(
                    prompt=usage.get("prompt_tokens") or 0,
                    cached=(usage.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
                    output=usage.get("completion_tokens") or 0,
                )
                if receipt["prompt"]:
                    spent = cost_vnd(
                        self.model,
                        receipt["prompt"],
                        receipt["cached"],
                        receipt["output"],
                        self.prices,
                    )
            return response, spent
        finally:
            self.ledger.settle(entry, spent, run=self.request.version, id=case_id, **receipt)
            used.update(receipt)

    def _post(self, body: Values, case_id: str, used: Counter[str]) -> tuple[httpx.Response, float]:
        """One answered request; a refused option is dropped as the app does."""
        spent = 0.0
        for attempt in range(6):
            for name in self._refused:
                body = adapt_body(body, f"'{name}'") or body
            r, cost = self._attempt(body, case_id, used)
            spent += cost
            if r.status_code == 400:
                fix = adapt_body(body, str(r.json().get("error", {}).get("message", "")))
                if fix is not None:
                    self._refused += [k for k in body if k not in fix]
                    body = fix
                    continue
            if r.status_code in (429, 500, 502, 503) and attempt < 5:
                time.sleep(self._wait_s * (attempt + 1))
                continue
            break
        return r, spent

    def ask(self, case: Values, repeat: int) -> Values:
        """The answer for one case, with the app's single retry of an invalid one."""
        key = self.key_of(case, repeat)
        if key in self.cache:
            return self.cache[key]
        text = self.text_of(case)
        messages = self.request.messages(text)
        body = chat_body(self.model, messages, self.request.schema, self.options, self.effort)
        row: Values = {"key": key, "id": case["id"], "repeat": repeat, "answer": None}
        row |= {"version": self.request.version, "error": None}
        used: Counter[str] = Counter()
        vnd, start = 0.0, time.perf_counter()
        for _ in (1, 2):
            r, spent = self._post(body, case["id"], used)
            vnd += spent
            if r.status_code >= 400:
                row["error"] = f"HTTP {r.status_code}"
                break
            try:
                raw = answer_text(r.json())
                LungExtraction.model_validate_json(raw)
                row |= {"answer": raw, "error": None}
                break
            except ValueError as err:
                row["error"] = f"invalid: {type(err).__name__}"
        row |= {"seconds": round(time.perf_counter() - start, 2), "vnd": round(vnd, 3), **used}
        if str(row["error"]).startswith("HTTP"):
            raise RuntimeError(f"{case['id']}: {row['error']}")  # not the model's answer
        with self._lock:
            self.cache[key] = row
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self._cache_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        return row


# -- summary ---------------------------------------------------------------------------------------

Result = tuple[Values, Values, Reading, Score]  # case, answer row, draft, score


def wanted(case: Values, form_id: str) -> set[str | None] | None:
    """The categories a form should give; None = the case cannot settle it.

    v2026 has two where an open question of the physicians decides between them.
    """
    if form_id == FORM_ID:
        return {case["expect"]["v2022"]["category"]}
    categories = case["expect"]["v2026"]["categories"]
    return set(categories) if categories else None


def category_table(results: list[Result], form_id: str) -> Values:
    """Categories alone, for a form whose own fields the gold does not hold."""
    out: Values = {"cannot settle": 0}
    for name in ("settled", "waiting"):
        out[name] = {"right": 0, "of": 0, "not right": []}
    for rs in _by_case(results).values():
        case = rs[0][0]
        want = wanted(case, form_id)
        if want is None:
            out["cannot settle"] += 1
            continue
        version = "v2022" if form_id == FORM_ID else "v2026"
        group = out["waiting" if case["expect"][version]["depends_on"] else "settled"]
        group["of"] += 1
        got = [d.category for _, _, d, _ in rs]
        if set(got) <= want:
            group["right"] += 1
        else:
            group["not right"].append(f"{case['id']} {got} not {sorted(map(str, want))}")
    for name in ("settled", "waiting"):
        out[name]["ci"] = _interval(wilson(out[name]["right"], out[name]["of"]))
    return out


def silently_low(case: Values, reading: Reading) -> bool:
    """A category below the expected one (or a missed 0) that no reminder questions."""
    want, got = case["expect"]["v2022"]["category"], reading.category
    if want is None or got is None or got == want or reading.reminders:
        return False
    return want == "0" or RANK[got] < RANK[want]


def _interval(pair: tuple[float, float]) -> str:
    return f"[{pair[0] * 100:.1f}-{pair[1] * 100:.1f}]"


def _by_case(results: list[Result]) -> dict[str, list[Result]]:
    out: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        out[r[0]["id"]].append(r)
    return out


def summarize(results: list[Result], form_slots: tuple[int, int]) -> Values:
    """The measures of one run; intervals draw whole cases, so repeats do not narrow them."""
    cases = _by_case(results)
    strict = [
        (sum(s.edits for *_, s in rs), sum(s.filled for *_, s in rs)) for rs in cases.values()
    ]
    exam, nodule = form_slots
    slots = [
        (
            sum(s.edits for *_, s in rs),
            sum(
                exam + nodule * (len(c["gold"]["nodules"]) + s.nodules_invented)
                for c, _, _, s in rs
            ),
        )
        for rs in cases.values()
    ]
    settled = {i: rs for i, rs in cases.items() if not rs[0][0]["expect"]["v2022"]["depends_on"]}
    waiting = {i: rs for i, rs in cases.items() if i not in settled}

    def category_ok(rs: list[Result]) -> bool:
        return all(d.category == c["expect"]["v2022"]["category"] for c, _, d, _ in rs)

    def share(group: dict[str, list[Result]], test: Any) -> Values:
        hits = sorted(i for i, rs in group.items() if test(rs))
        lo, hi = wilson(len(hits), len(group))
        return {"cases": len(hits), "of": len(group), "ci": _interval((lo, hi)), "ids": hits}

    seconds = [a["seconds"] for _, a, _, _ in results]
    vnd = [a["vnd"] for _, a, _, _ in results]
    total = Counter[str]()
    for *_, s in results:
        for name in ("right", "wrong", "missed", "invented", "misplaced", "flipped", "lost"):
            total[name] += len(getattr(s, name))
        total["nodules_missed"] += s.nodules_missed
        total["nodules_invented"] += s.nodules_invented

    def rate(pairs: list[tuple[int, int]]) -> str:
        value = sum(a for a, _ in pairs) / max(sum(b for _, b in pairs), 1)
        return f"{value * 100:.1f} % {_interval(boot_ratio(pairs))}"

    return {
        "cases": len(cases),
        "readings": len(results),
        "no_answer": sum(a["answer"] is None for _, a, _, _ in results),
        "edit_rate_filled": rate(strict),
        "edit_rate_form": rate(slots),
        "values": dict(total),
        "category_right_every_run": share(settled, category_ok),
        "category_right_waiting": share(waiting, category_ok),
        "category_silently_low": share(
            cases, lambda rs: any(silently_low(c, d) for c, _, d, _ in rs)
        ),
        "category_varies": share(cases, lambda rs: len({d.category for _, _, d, _ in rs}) > 1),
        "negation_flipped": share(cases, lambda rs: any(s.flipped for *_, s in rs)),
        "abnormal_lost": share(cases, lambda rs: any(s.lost for *_, s in rs)),
        "misplaced": share(cases, lambda rs: any(s.misplaced for *_, s in rs)),
        "latency_s": {"p50": percentile(seconds, 0.5), "p95": percentile(seconds, 0.95)},
        "vnd": {"mean": round(statistics.fmean(vnd), 1), "p95": round(percentile(vnd, 0.95), 1)},
    }


def field_table(results: list[Result]) -> str:
    """Right / wrong / missed / invented per field, the most edited first."""
    rows: dict[str, Counter[str]] = defaultdict(Counter)
    for *_, s in results:
        for name in ("right", "wrong", "missed", "invented"):
            for path in getattr(s, name):
                rows[field_key(path)][name] += 1
    out = ["| Field | Right | Wrong | Missed | Invented |", "| --- | --- | --- | --- | --- |"]
    for key, c in sorted(
        rows.items(), key=lambda kv: (kv[1]["right"] - sum(kv[1].values()), kv[0])
    ):
        out.append(f"| `{key}` | {c['right']} | {c['wrong']} | {c['missed']} | {c['invented']} |")
    return "\n".join(out)


def errors_text(results: list[Result]) -> str:
    """Every error with its values, to read prompt cases by."""
    out = []
    for case, _, draft, s in results:
        want = case["expect"]["v2022"]["category"]
        if not (s.edits or s.flipped or draft.category != want):
            continue
        out.append(f"{case['id']} category {draft.category} (expected {want}) {draft.reminders}")
        for name in ("wrong", "missed", "invented", "flipped", "misplaced"):
            if paths := getattr(s, name):
                out.append(f"  {name}: {', '.join(paths)}")
        out.append(f"  read: {json.dumps([draft.fields, draft.nodules], ensure_ascii=False)}")
    return "\n".join(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n", 1)[0])
    ap.add_argument("--split", choices=("dev", "test"), default="dev")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--limit", type=int, help="first N cases")
    ap.add_argument("--version", default="v1", help="prompt version of the form pack")
    ap.add_argument("--form", default=FORM_ID, help="lungrads-2026: categories only")
    ap.add_argument("--gold", action="store_true", help="score the gold values, no model")
    ap.add_argument("--model", default="gpt-6-luna")
    ap.add_argument("--effort", default="low")
    ap.add_argument("--cap-vnd", type=float, default=OWNER_LIMIT_VND * 0.9)
    ap.add_argument("--env-file", type=Path, default=ROOT / ".env")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--estimate", action="store_true", help="tokens and cost, no call")
    ap.add_argument("--cached", action="store_true", help="score earlier answers, no call")
    ap.add_argument(
        "--level-shorthand",
        action="store_true",
        help='read "T4" as "tirads 4", as the app did before 2026-12-24',
    )
    ap.add_argument("--totals", action="store_true", help="cost and count only, no score")
    ap.add_argument("--errors", action="store_true", help="print every error (prompt cases only)")
    a = ap.parse_args()
    if a.errors and a.split == "test":
        ap.error("--errors shows cases; the test cases stay unseen")
    cases = [json.loads(x) for x in CASES.read_text("utf-8").splitlines()]
    cases = [c for c in cases if c["split"] == a.split][: a.limit]
    prices = json.loads(PRICES.read_text("utf-8"))
    shared = shared_ledger(ROOT)
    old = old_worktree_ledgers(ROOT, WORK.relative_to(ROOT))
    if old:
        paths = ", ".join(map(str, old))
        ap.error(f"reconcile existing ledgers into {shared.parent} before running: {paths}")
    ledger = Ledger(shared, a.cap_vnd)
    offline = a.estimate or a.cached or a.gold
    key = "" if offline else (dotenv_values(a.env_file).get("V2R_OPENAI_API_KEY") or "")
    if not (key or offline):
        ap.error("V2R_OPENAI_API_KEY is not in the env file")
    runner = Runner(
        a.model, a.effort, a.version, key, prices, ledger, WORK / "calls.jsonl", form_id=a.form
    )
    runner.level_shorthand = a.level_shorthand
    todo = [(c, r) for r in range(a.repeats) for c in cases]
    new = [(c, r) for c, r in todo if runner.key_of(c, r) not in runner.cache]
    print(f"{runner.request.version}: {len(todo)} readings, {len(new)} to pay for; "
          f"{ledger.spent_vnd:.0f} VND spent of {a.cap_vnd:.0f}")  # fmt: skip
    if a.estimate:
        text = runner.text_of(cases[0])
        messages = runner.request.messages(text)
        body = chat_body(a.model, messages, runner.request.schema, runner.options, a.effort)
        worst = runner.worst_case_vnd(body)
        chars = len(json.dumps(body, ensure_ascii=False))
        print(f"request {chars} characters; reserve {worst:.0f} VND per attempt, "
              f"{worst * len(new):.0f} VND for one attempt per new reading")  # fmt: skip
        return 0
    if a.gold:
        todo = [(c, 0) for c in cases]
    elif a.cached:
        todo = [t for t in todo if t not in new]
    else:
        try:
            with ThreadPoolExecutor(a.workers) as pool:
                list(pool.map(lambda t: runner.ask(*t), new))
        except BudgetError as err:
            print(f"stopped by the budget: {err}", file=sys.stderr)
            todo = [(c, r) for c, r in todo if runner.key_of(c, r) in runner.cache]
    receipts = ledger.rows
    total = sum(r["vnd"] for r in receipts)
    print(f"ledger: {total:.1f} VND in {sum(r['calls'] for r in receipts)} calls, "
          f"{sum(r.get('prompt', 0) for r in receipts)} prompt tokens "
          f"({sum(r.get('cached', 0) for r in receipts)} cached), "
          f"{sum(r.get('output', 0) for r in receipts)} output tokens")  # fmt: skip
    if a.totals or not todo:
        return 0
    app = AppReading(a.form)
    try:
        results = []
        for case, repeat in todo:
            row = (
                {"answer": answer_of(case), "seconds": 0.0, "vnd": 0.0}
                if a.gold
                else runner.ask(case, repeat)
            )
            draft = app.read(case, row["answer"])
            results.append((case, row, draft, score(case, draft.fields, draft.nodules)))
        exam, nodule = asked_fields(app.system.ontology)
    finally:
        app.close()
    if a.form != FORM_ID:
        seconds, vnd = ([r[k] for _, r, _, _ in results] for k in ("seconds", "vnd"))
        cost = {"p95 s": percentile(seconds, 0.95), "mean VND": round(statistics.fmean(vnd), 1)}
        table = category_table(results, a.form)
        print(json.dumps({**table, **cost}, ensure_ascii=False, indent=1))
        return 0
    print(json.dumps(summarize(results, (len(exam), len(nodule))), ensure_ascii=False, indent=1))
    print(errors_text(results) if a.errors else field_table(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
