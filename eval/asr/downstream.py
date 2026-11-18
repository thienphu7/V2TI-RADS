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

from score import score_case  # noqa: E402  (eval/slm/score.py)

from app.domain.dictation.extraction import SegmentInput, extract  # noqa: E402
from app.domain.findings.fields import merge  # noqa: E402
from app.services.reports import to_contract  # noqa: E402

CASES = ROOT / "eval/slm/data/cases.jsonl"
# report fields named in the benchmark brief, in this order
FIELDS = [
    "nodule_composition", "nodule_echogenicity", "nodule_shape", "nodule_margin",
    "nodule_echogenic_foci", "nodule_size", "lobe_size", "nodule_count", "physician_tirads",
    "e2e_tr", "echotexture", "lymph_impression",
]  # fmt: skip


def contract(segments: list[str]) -> str:
    ex = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(segments)])
    fields, ids = merge(ex, {})
    return json.dumps(to_contract(fields, ids).model_dump(mode="json"), ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--work-dir")
    # round-1 transcripts kept in cases.jsonl (field "asr", one string per model, 20 s cuts)
    group.add_argument("--cases-asr", action="store_true")
    ap.add_argument("--out", required=True)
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
