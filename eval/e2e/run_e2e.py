"""End-to-end KPI benchmark: edit rate, latency and cost per case for ASR x SLM pipelines.

Usage (project venv):
  uv run --all-extras python eval/e2e/run_e2e.py --work-dir <bench>/work-app-r2 \
      --asr script gipformer1.5-68m+hotwords2 deepgram_nova-3+keyterms \
      --slm none gpt-6-luna --effort low --out eval/results/e2e

Design: docs/superpowers/specs/2026-12-08-kpi-benchmark-design.md.

For each test-split recording and each pipeline (ASR transcript x SLM):

1. transcript lines: the ASR's utterances (local engines decode the app's cuts), or the API's
   whole-recording text split into sentences; ``script`` = the reading script (perfect ASR);
2. exactly what the app does at the end of a dictation: the rules on the lines, the app's SLM
   request (``extraction_request``) on ``slm_input(lines)``, validated as ``TiradsExtraction``
   (one retry when invalid, as the app), ``merge_slm`` -> ``merge`` (no physician overrides)
   -> ``to_contract``; ``--slm none`` = rules only;
3. scored with eval/slm/score.py against the gold of the script.

KPIs per case (definitions in the design):

- edit rate = (wrong + invented + omitted slots) / slots in the report, where the report's slots
  are the gland and lymph slots plus every slot of each gold nodule and each phantom nodule;
- latency = ASR seconds after the physician stops + SLM call seconds (retries included). A local
  engine decodes while the physician speaks: only its last utterance counts; an API transcribes
  the whole recording after the stop;
- cost = API list prices (eval/e2e/prices.json) of the ASR audio and the SLM tokens, in VND.

SLM calls are cached in <out>/calls.jsonl (key: model, effort, input text), so a rerun only
pays for new calls. Writes <out>/e2e_summary.csv, <out>/e2e_per_case.csv and prints the table.
"""

import argparse
import csv
import hashlib
import json
import random
import re
import statistics
import sys
import time
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "slm"))

from score import GLAND_SLOTS, NODULE_SLOTS, score_case, score_slots  # noqa: E402

from app.adapters.slm.openai_compat import (  # noqa: E402
    adapt_body,
    answer_text,
    chat_body,
    provider_options,
)
from app.domain.common.extraction_result import SegmentInput  # noqa: E402
from app.domain.common.fields import merge  # noqa: E402
from app.domain.tirads.dictation.extraction import extract  # noqa: E402
from app.domain.tirads.dictation.slm_merge import SlmSource, merge_slm  # noqa: E402
from app.domain.tirads.fields import TIRADS_REGISTRY  # noqa: E402
from app.forms.tirads import get_ontology  # noqa: E402
from app.forms.tirads.prompt import extraction_request  # noqa: E402
from app.schemas.extraction import TiradsExtraction  # noqa: E402
from app.services.reports import to_contract  # noqa: E402
from app.services.slm import slm_input  # noqa: E402

CASES = ROOT / "eval/slm/data/cases.jsonl"
PRICES = Path(__file__).with_name("prices.json")
OPENAI = "https://api.openai.com/v1"
N_BOOT = 2000
LYMPH_SLOTS = 2  # right and left impression
_SENTENCE = re.compile(r"(?<=[.!?;])\s+|\n+")


def lines_of(row: dict) -> list[str]:
    """Transcript lines of one hyp row: the app's utterances, or an API text split in sentences."""
    segs = [s for s in row.get("segments") or [row.get("hyp", "")] if s.strip()]
    if len(segs) == 1:
        segs = [s for s in _SENTENCE.split(segs[0]) if s.strip()]
    return segs


def report_slots(gold: dict, phantoms: int) -> int:
    """Slots of the report the physician checks (see the module docstring)."""
    return len(GLAND_SLOTS) + LYMPH_SLOTS + len(NODULE_SLOTS) * (len(gold["nodules"]) + phantoms)


def edits_of(gold: dict, contract_json: str) -> tuple[int, int, int]:
    """(slots to change, slots in the report, slots holding a value in the gold or the draft).

    The third is the stricter denominator: it leaves out the slots both leave empty.
    """
    slots = score_slots(gold, json.loads(contract_json))
    edits = slots["wrong"][0] + slots["unsupported"][0] + slots["omitted"][0]
    both = slots["slot_precision"][0] + slots["wrong"][0]
    filled = slots["unsupported"][1] + slots["omitted"][1] - both
    return edits, report_slots(gold, slots["phantom_nodules"][0]), filled


class Slm:
    """The app's SLM request over the OpenAI API, cached, with token usage for the cost."""

    def __init__(self, key: str, effort: str, cache: Path) -> None:
        self.request = extraction_request(get_ontology())
        self.options = provider_options(OPENAI, self.request.options)
        self.effort = effort
        self.http = httpx.Client(
            base_url=OPENAI, headers={"Authorization": f"Bearer {key}"}, timeout=300
        )
        self.cache_path = cache
        self.cache: dict[str, dict] = {}
        if cache.exists():
            with open(cache, encoding="utf-8") as f:
                for line in f:
                    j = json.loads(line)
                    self.cache[j["key"]] = j
        self.refused: dict[str, list[str]] = {}

    def _post(self, model: str, body: dict) -> httpx.Response:
        for key in self.refused.get(model, []):
            if key in body:
                body = adapt_body(body, f"'{key}'") or body
        for attempt in range(6):
            r = self.http.post("/chat/completions", json=body)
            if r.status_code == 400:
                try:
                    message = str(r.json().get("error", {}).get("message", ""))
                except ValueError:
                    message = ""
                fix = adapt_body(body, message)
                if fix is not None:
                    self.refused.setdefault(model, []).extend(k for k in body if k not in fix)
                    body = fix
                    continue
            if r.status_code in (429, 500, 502, 503):
                time.sleep(5 * (attempt + 1))
                continue
            return r
        return r

    def ask(self, model: str, text: str) -> dict:
        """One app extraction (with the app's single retry on an invalid answer)."""
        key = hashlib.sha256(
            json.dumps([model, self.effort, self.request.version, text]).encode()
        ).hexdigest()
        if key in self.cache:
            return self.cache[key]
        messages = self.request.messages(text)
        rec: dict = {"key": key, "model": model, "effort": self.effort, "calls": []}
        t0 = time.perf_counter()
        for _ in (1, 2):
            body = chat_body(model, messages, self.request.schema, self.options, self.effort)
            r = self._post(model, body)
            if r.status_code >= 400:
                rec.update(extraction=None, error=f"HTTP {r.status_code}: {r.text[:200]}")
                break
            j = r.json()
            u = j.get("usage") or {}
            rec["calls"].append(
                {
                    "prompt": u.get("prompt_tokens") or 0,
                    "cached": (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0,
                    "output": u.get("completion_tokens") or 0,
                }
            )
            raw = answer_text(j)
            try:
                TiradsExtraction.model_validate_json(raw)
                rec.update(extraction=raw, error=None)
                break
            except ValueError as e:
                rec.update(extraction=None, error=f"invalid: {type(e).__name__}")
        rec["seconds"] = round(time.perf_counter() - t0, 2)
        with open(self.cache_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        self.cache[key] = rec
        return rec


def draft(lines: list[str], slm_rec: dict | None, model: str, slm_only: bool = False) -> str:
    """The contract JSON the app shows the physician for these lines and this SLM answer.

    ``slm_only``: the SLM's answer alone, no rule-based extraction (an invalid answer = empty).
    """
    if slm_only:
        raw = (slm_rec or {}).get("extraction") or '{"nodules": []}'
        ex = (
            TiradsExtraction.model_validate_json(raw)
            if slm_rec and slm_rec.get("extraction")
            else None
        )
        return json.dumps(ex.model_dump(mode="json"), ensure_ascii=False) if ex else raw
    segs = [SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines)]
    rules = extract(segs)
    if slm_rec is not None and slm_rec.get("extraction"):
        ex = TiradsExtraction.model_validate_json(slm_rec["extraction"])
        last = segs[-1].id if segs else "s0"
        rules, _ = merge_slm(rules, ex, SlmSource(model=model, segment_id=last))
    fields, ids = merge(rules, {}, TIRADS_REGISTRY)
    return json.dumps(to_contract(fields, ids).model_dump(mode="json"), ensure_ascii=False)


def asr_cost_vnd(name: str, row: dict, prices: dict) -> float:
    """List price of transcribing one recording, in VND (0 for local engines and the script)."""
    base = name.split("+")[0]
    p = prices["asr"].get(base)
    if p is None:
        return 0.0
    usd = 0.0
    if "usd_per_min" in p:
        rate = p["usd_per_min"] + (p.get("keyterms_usd_per_min", 0) if "+keyterms" in name else 0)
        usd = rate * max(row.get("audio_s", 0), p.get("min_billed_s", 0)) / 60
    if "usd_per_m_audio_in" in p:
        u = row.get("usage") or {}
        audio = u.get("audio_tokens") or 0
        text_in = (u.get("prompt_tokens") or 0) - audio
        out = (u.get("output_tokens") or 0) + (u.get("thoughts_tokens") or 0)
        usd = (
            audio * p["usd_per_m_audio_in"]
            + text_in * p["usd_per_m_text_in"]
            + out * p["usd_per_m_out"]
        ) / 1e6
    return usd * prices["vnd_per_usd"]


def slm_cost_vnd(model: str, rec: dict | None, prices: dict) -> float:
    if rec is None:
        return 0.0
    p = prices["llm"][model]
    usd = sum(
        (c["prompt"] - c["cached"]) * p["in"]
        + c["cached"] * p["cached_in"]
        + c["output"] * p["out"]
        for c in rec["calls"]
    )
    return usd / 1e6 * prices["vnd_per_usd"]


def asr_latency(name: str, row: dict) -> float:
    """ASR seconds after the stop: an API transcribes it all, a local engine its last utterance."""
    secs = row.get("seg_s") or []
    if name == "script" or not secs:
        return 0.0
    return secs[-1]


def boot_ci(xs: list[float]) -> tuple[float, float]:
    rnd = random.Random(0)
    means = sorted(statistics.fmean(rnd.choices(xs, k=len(xs))) for _ in range(N_BOOT))
    return means[int(0.025 * N_BOOT)], means[int(0.975 * N_BOOT) - 1]


def pctl(xs: list[float], q: float) -> float:
    s = sorted(xs)
    return s[min(len(s) - 1, int(q * len(s)))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--asr", nargs="+", required=True, help="hyp names, or 'script'")
    ap.add_argument("--slm", nargs="+", required=True, help="OpenAI models, or 'none'")
    ap.add_argument("--effort", default="", help="reasoning_effort for every SLM model")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, help="first N cases only (smoke test)")
    ap.add_argument(
        "--slm-only", action="store_true", help="the SLM's answer alone, without the rules"
    )
    a = ap.parse_args()
    work, out = Path(a.work_dir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    prices = json.loads(PRICES.read_text(encoding="utf-8"))
    with open(CASES, encoding="utf-8") as f:
        cases = {j["id"]: j for j in map(json.loads, f)}
    with open(work / "manifest.jsonl", encoding="utf-8") as f:
        ids = [j["id"] for j in map(json.loads, f) if cases[j["id"]]["split"] == "test"]
    ids = ids[: a.limit]
    key = dotenv_values(ROOT / ".env").get("V2R_OPENAI_API_KEY") or ""
    slm = Slm(key, a.effort, out / "calls.jsonl") if any(m != "none" for m in a.slm) else None

    summary, per_case = [], []
    for asr in a.asr:
        if asr == "script":
            rows = {
                i: {"segments": [ln for ln in cases[i]["input"].splitlines() if ln.strip()]}
                for i in ids
            }
        else:
            with open(work / "hyp" / f"{asr}.jsonl", encoding="utf-8") as f:
                rows = {j["id"]: j for j in map(json.loads, f)}
        missing = [i for i in ids if i not in rows]
        for model in a.slm:
            edits, strict, lat, cost, clean, errors = [], [], [], [], 0, 0
            for cid in ids:
                if cid not in rows:
                    continue
                lines = lines_of(rows[cid])
                rec = None
                if model != "none":
                    assert slm is not None
                    rec = slm.ask(model, slm_input(lines))
                    errors += rec.get("extraction") is None
                contract = draft(lines, rec, model, a.slm_only)
                gold = cases[cid]["gold"]
                n_edit, n_slots, n_filled = edits_of(gold, contract)
                _, crit = score_case(gold, contract)
                clean += not crit
                e = n_edit / n_slots
                t = asr_latency(asr, rows[cid]) + (rec["seconds"] if rec else 0.0)
                c = asr_cost_vnd(asr, rows[cid], prices) + (
                    slm_cost_vnd(model, rec, prices) if model != "none" else 0.0
                )
                edits.append(e)
                strict.append(n_edit / max(n_filled, 1))
                lat.append(t)
                cost.append(c)
                per_case.append(
                    {
                        "asr": asr,
                        "slm": model,
                        "id": cid,
                        "edits": n_edit,
                        "slots": n_slots,
                        "filled": n_filled,
                        "edit_rate": round(e, 4),
                        "latency_s": round(t, 2),
                        "cost_vnd": round(c, 1),
                        "critical": "; ".join(crit),
                    }
                )
            if not edits:
                continue
            lo, hi = boot_ci(edits)
            row = {
                "asr": asr,
                "slm": model + (" (only)" if a.slm_only else ""),
                "effort": a.effort if model != "none" else "",
                "cases": len(edits),
                "missing": len(missing),
                "slm_errors": errors,
                "edit_rate": round(statistics.fmean(edits), 4),
                "edit_ci_lo": round(lo, 4),
                "edit_ci_hi": round(hi, 4),
                "edit_rate_filled": round(statistics.fmean(strict), 4),
                "no_critical": clean,
                "latency_p50_s": round(pctl(lat, 0.5), 2),
                "latency_p95_s": round(pctl(lat, 0.95), 2),
                "cost_mean_vnd": round(statistics.fmean(cost), 1),
                "cost_p95_vnd": round(pctl(cost, 0.95), 1),
            }
            row["pass"] = "".join(
                (
                    "E" if row["edit_ci_hi"] < 0.10 else "-",
                    "L" if row["latency_p95_s"] < 25 else "-",
                    "C" if row["cost_p95_vnd"] < 500 else "-",
                )
            )
            summary.append(row)
            print(json.dumps(row, ensure_ascii=False), flush=True)

    tag = (f"_{a.effort}" if a.effort else "") + ("_slm_only" if a.slm_only else "")
    for name, rows_out in (("e2e_summary", summary), ("e2e_per_case", per_case)):
        path = out / f"{name}{tag}.csv"
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows_out[0]))
            w.writeheader()
            w.writerows(rows_out)


if __name__ == "__main__":
    main()
