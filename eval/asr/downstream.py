"""Downstream accuracy: run the app's rule-based extraction on each model's transcripts.

Usage (project venv, it imports the backend):
  uv run --all-extras python eval/asr/downstream.py --work-dir <bench>/work-app-r2 \
      --out eval/results/asr-round2-app
  uv run --all-extras python eval/asr/downstream.py --cases-asr --out <dir>   # round-1 asr field

For every hyp/<model>.jsonl in the work dir, each recording's segments go through exactly
what the app does with a finished dictation: one SegmentInput per decoded utterance,
`extract` -> `merge` (no physician overrides) -> `to_contract`. The contract JSON is scored
against the gold extraction of the same script (eval/slm/data/cases.jsonl) with the SLM
benchmark's own `score_case`, so the fields and tolerances are the ones used there.

A `script` row runs the same steps on the reading script itself (one line = one segment):
the extractor's ceiling with perfect ASR.

Only cases of the test split are scored: few-shot cases helped build the prompt and the rules
(SYN-129 is a prompt example), so they inflate a score. ``--include-fewshot`` scores them too,
to reproduce reports made before 2026-11-24.

Besides field accuracy, each row has the invented / missing value rates of `score_case`
(unsupported, wrong, omitted, phantom and dropped nodules: lower is better; slot precision and
recall: higher is better).

Writes <out>/downstream_summary.csv (per model: field accuracy, cases without a critical
error) and <out>/downstream_per_case.csv (per model and recording: critical errors).
"""

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "slm"))

from score import SLOT_SCORES, score_case  # noqa: E402  (eval/slm/score.py)

from app.domain.common.extraction_result import SegmentInput  # noqa: E402
from app.domain.common.fields import merge  # noqa: E402
from app.domain.tirads.dictation.extraction import extract  # noqa: E402
from app.domain.tirads.fields import TIRADS_REGISTRY  # noqa: E402
from app.services.reports import to_contract  # noqa: E402

CASES = ROOT / "eval/slm/data/cases.jsonl"
# report fields named in the benchmark brief, in this order, then the invented / missing rates
FIELDS = [
    "nodule_composition", "nodule_echogenicity", "nodule_shape", "nodule_margin",
    "nodule_echogenic_foci", "nodule_segment", "nodule_size", "lobe_size", "nodule_count",
    "physician_tirads", "e2e_tr", "echotexture", "lymph_impression", *SLOT_SCORES,
]  # fmt: skip


def split_ids(
    cases: dict[str, dict], ids: list[str], include_fewshot: bool
) -> tuple[list[str], list[str]]:
    """(ids to score, few-shot ids left out), in the given order."""
    if include_fewshot:
        return list(ids), []
    kept = [i for i in ids if cases[i]["split"] == "test"]
    return kept, [i for i in ids if i not in kept]


def contract(segments: list[str]) -> str:
    ex = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(segments)])
    fields, ids = merge(ex, {}, TIRADS_REGISTRY)
    return json.dumps(to_contract(fields, ids).model_dump(mode="json"), ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--work-dir")
    # round-1 transcripts kept in cases.jsonl (field "asr", one string per model, 20 s cuts)
    group.add_argument("--cases-asr", action="store_true")
    ap.add_argument("--out", required=True)
    ap.add_argument(
        "--include-fewshot", action="store_true", help="also score few-shot cases (old reports)"
    )
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(CASES, encoding="utf-8") as f:
        cases = {j["id"]: j for j in map(json.loads, f)}
    if a.cases_asr:
        ids = [i for i, c in cases.items() if c.get("asr")]
    else:
        with open(Path(a.work_dir) / "manifest.jsonl", encoding="utf-8") as f:
            ids = [json.loads(line)["id"] for line in f]
    ids, left_out = split_ids(cases, ids, a.include_fewshot)
    if left_out:
        print(f"{len(left_out)} few-shot cases not scored ({', '.join(left_out)}); "
              "--include-fewshot scores them")  # fmt: skip

    runs: dict[str, dict[str, list[str]]] = {
        "script": {i: [ln for ln in cases[i]["input"].splitlines() if ln.strip()] for i in ids}
    }
    if a.cases_asr:
        for model in sorted({m for i in ids for m in cases[i]["asr"]}):
            runs[model] = {i: [cases[i]["asr"][model]] for i in ids if model in cases[i]["asr"]}
    else:
        for p in sorted((Path(a.work_dir) / "hyp").glob("*.jsonl")):
            with open(p, encoding="utf-8") as f:
                runs[p.stem] = {
                    j["id"]: j.get("segments") or [j["hyp"]] for j in map(json.loads, f)
                }

    summary, per_case = [], []
    for name, hyps in runs.items():
        tot: dict[str, list[int]] = defaultdict(lambda: [0, 0])
        clean = 0
        for cid in ids:
            r, crit = score_case(cases[cid]["gold"], contract(hyps.get(cid, [])))
            for k, (ok, n) in r.items():
                tot[k][0] += ok
                tot[k][1] += n
            clean += not crit
            per_case.append({"model": name, "id": cid, "critical": "; ".join(crit)})
        row: dict[str, object] = {"model": name, "cases": len(ids), "no_critical": clean}
        row["no_critical_rate"] = round(clean / len(ids), 4)
        for k in FIELDS:
            ok, n = tot.get(k, (0, 0))
            row[k] = round(ok / n, 4) if n else ""
            row[k + "_n"] = n
        summary.append(row)
        print(f"{name:<44}{clean:>3}/{len(ids)}  " + " ".join(
            f"{k.replace('nodule_', '')[:6]}={row[k]:.2f}" for k in FIELDS if row[k] != ""
        ))  # fmt: skip

    with open(out / "downstream_summary.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    with open(out / "downstream_per_case.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(per_case[0]))
        w.writeheader()
        w.writerows(per_case)


if __name__ == "__main__":
    main()
