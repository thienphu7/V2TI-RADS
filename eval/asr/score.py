"""Score ASR hypotheses against the reading scripts.

Usage:
  python eval/asr/score.py --work-dir <dir> --out <results dir>

Metrics (micro-averaged over all recordings, after textnorm.normalize):
  WER / CER          standard error rates
  NumER              error rate on reference tokens that belong to numbers ("mười một chấm ba")
  TermER             error rate on reference tokens inside domain terms (TERMS)
  TR-Acc             share of TI-RADS values ("tirads 4") recognised exactly
95% CI for WER and NumER: bootstrap over recordings.
"""

import argparse
import csv
import json
import random
from pathlib import Path

import jiwer
from models import MODELS
from textnorm import mark_positions, normalize

N_BOOT = 1000


def ref_errors(ref: list[str], hyp: list[str]) -> list[bool]:
    """Per reference token: True if substituted or deleted in the alignment."""
    out = jiwer.process_words(" ".join(ref), " ".join(hyp) or "<empty>")
    err = [False] * len(ref)
    for chunk in out.alignments[0]:
        if chunk.type in ("substitute", "delete"):
            for i in range(chunk.ref_start_idx, chunk.ref_end_idx):
                err[i] = True
    return err


def score_one(reference: str, hypothesis: str) -> dict[str, int]:
    """Error/total counts for one recording."""
    ref, hyp = normalize(reference).split(), normalize(hypothesis).split()
    m = jiwer.process_words(" ".join(ref), " ".join(hyp) or "<empty>")
    c = jiwer.process_characters(" ".join(ref), " ".join(hyp) or "<empty>")
    err = ref_errors(ref, hyp)
    pos = mark_positions(ref)
    row = {
        "w_err": m.substitutions + m.deletions + m.insertions,
        "w_tot": len(ref),
        "c_err": c.substitutions + c.deletions + c.insertions,
        "c_tot": c.hits + c.substitutions + c.deletions,
    }
    for key, idx in pos.items():
        row[f"{key}_err"] = sum(err[i] for i in idx)
        row[f"{key}_tot"] = len(idx)
    return row


def rate(rows: list[dict[str, int]], key: str) -> float:
    tot = sum(r[f"{key}_tot"] for r in rows)
    return sum(r[f"{key}_err"] for r in rows) / tot if tot else float("nan")


def ci(rows: list[dict[str, int]], key: str) -> tuple[float, float]:
    rng = random.Random(0)
    vals = sorted(rate([rng.choice(rows) for _ in rows], key) for _ in range(N_BOOT))
    return vals[int(0.025 * N_BOOT)], vals[int(0.975 * N_BOOT) - 1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    work, out = Path(a.work_dir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    with open(work / "manifest.jsonl", encoding="utf-8") as f:
        refs = {j["id"]: j for j in map(json.loads, f)}

    summary, per_file = [], []
    for spec in MODELS:
        run_path = work / "runs" / f"{spec.name}.json"
        run = json.loads(run_path.read_text(encoding="utf-8")) if run_path.exists() else {}
        hyp_path = work / "hyp" / f"{spec.name}.jsonl"
        if run.get("status") != "ok" or not hyp_path.exists():
            summary.append(
                {
                    "model": spec.name,
                    "params": spec.params,
                    "status": run.get("status", "not run"),
                    "error": run.get("error", ""),
                }
            )
            continue
        with open(hyp_path, encoding="utf-8") as f:
            hyps = {j["id"]: j["hyp"] for j in map(json.loads, f)}
        rows = []
        for cid, r in refs.items():
            s = score_one(r["reference"], hyps.get(cid, ""))
            rows.append(s)
            per_file.append(
                {
                    "model": spec.name,
                    "id": cid,
                    "type": r["type"],
                    "wer": round(s["w_err"] / s["w_tot"], 4),
                    "num_er": round(s["num_err"] / max(s["num_tot"], 1), 4),
                    "hyp_norm": normalize(hyps.get(cid, "")),
                }
            )
        wl, wh = ci(rows, "w")
        nl, nh = ci(rows, "num")
        summary.append(
            {
                "model": spec.name,
                "params": spec.params,
                "status": "ok",
                "device": run["device"],
                "compute_type": run["compute_type"],
                "wer": round(rate(rows, "w"), 4),
                "wer_ci": f"{wl:.3f}-{wh:.3f}",
                "cer": round(rate(rows, "c"), 4),
                "num_er": round(rate(rows, "num"), 4),
                "num_er_ci": f"{nl:.3f}-{nh:.3f}",
                "term_er": round(rate(rows, "term"), 4),
                "tr_acc": round(1 - rate(rows, "tr"), 4),
                "rtf": run["rtf"],
                "gpu_mb": run["gpu_mb"],
                "ram_mb": run["ram_mb"],
                "load_s": run["load_s"],
            }
        )

    fields = sorted(
        {k for s in summary for k in s},
        key=lambda k: list(summary[0]).index(k) if k in summary[0] else 99,
    )
    with open(out / "summary.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(summary)
    with open(out / "per_file.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(per_file[0]))
        w.writeheader()
        w.writerows(per_file)
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=1), encoding="utf-8"
    )

    ok = sorted((s for s in summary if s["status"] == "ok"), key=lambda s: s["wer"])
    print(
        f"{'model':<28}{'WER':>7}{'CER':>7}{'NumER':>7}{'TermER':>7}{'TR':>6}{'RTF':>7}{'VRAM':>6}"
    )
    for s in ok:
        print(
            f"{s['model']:<28}{s['wer']:>7.1%}{s['cer']:>7.1%}{s['num_er']:>7.1%}"
            f"{s['term_er']:>7.1%}{s['tr_acc']:>6.0%}{s['rtf']:>7.3f}{s['gpu_mb']:>6}"
        )
    for s in summary:
        if s["status"] != "ok":
            print(f"{s['model']:<28}{s['status']} {s.get('error', '')}")


if __name__ == "__main__":
    main()
