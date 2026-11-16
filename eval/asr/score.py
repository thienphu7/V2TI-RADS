"""Score ASR hypotheses against the reading scripts.

Usage:
  python eval/asr/score.py --work-dir <dir> --out <results dir>

Metrics (micro-averaged over all recordings, after textnorm.normalize):
  WER / CER          standard error rates
  NumER              error rate on reference tokens that belong to numbers ("mười một chấm ba")
  TermER             error rate on reference tokens inside domain terms (TERMS)
  TR-Acc             share of TI-RADS values ("tirads 4") recognised exactly
95% CI for WER and NumER: bootstrap over recordings.

Hallucination checks, for the biasing variants (biasing.py):
  Ins        insertions per reference word
  TermFP     domain terms written beyond what the reading says, per reference term
             (a term the reader did not say, or said fewer times)
  NegER      negated findings ("không có vi vôi hóa", "bờ không đều" ...) added or lost,
             per reference negation
  Copy       segments holding 5+ consecutive words of the prompt that the reading lacks
  Noise      words written on noise.jsonl clips (no speech), and the share of clips with any
"""

import argparse
import csv
import json
import random
from pathlib import Path

import jiwer
from biasing import GLOSSARY_PROMPT
from models import MODELS
from textnorm import TERMS, mark_positions, normalize

N_BOOT = 1000
NEGATIONS = [
    "không có vi vôi hóa", "không vôi hóa", "không có vôi hóa", "bờ không đều", "bờ không rõ",
    "không đồng nhất", "giới hạn không rõ", "không thấy hạch", "không tạo khối",
]  # fmt: skip
# negated finding -> the same finding without the negation: writing the second where the
# reader said the first changes the score (e.g. +3 points for microcalcifications)
POLARITY = {
    "không có vi vôi hóa": "vi vôi hóa", "không vôi hóa": "vôi hóa", "bờ không đều": "bờ đều",
    "giới hạn không rõ": "giới hạn rõ", "không đồng nhất": "đồng nhất",
}  # fmt: skip
_PROMPT = normalize(GLOSSARY_PROMPT).split()
_PROMPT_5 = {tuple(_PROMPT[i : i + 5]) for i in range(len(_PROMPT) - 4)}


def count_phrases(tokens: list[str], phrases: list[str]) -> dict[str, int]:
    """Non-overlapping occurrences, longest phrase first ("vi vôi hóa" is not also "vôi hóa")."""
    taken = [False] * len(tokens)
    out: dict[str, int] = {}
    for phrase in sorted(phrases, key=lambda p: -len(p.split())):
        p = phrase.split()
        for i in range(len(tokens) - len(p) + 1):
            if tokens[i : i + len(p)] == p and not any(taken[i : i + len(p)]):
                out[phrase] = out.get(phrase, 0) + 1
                for k in range(i, i + len(p)):
                    taken[k] = True
    return out


def excess(ref: dict[str, int], hyp: dict[str, int]) -> tuple[int, int]:
    """(occurrences in hyp beyond ref, |hyp - ref| summed)."""
    keys = set(ref) | set(hyp)
    extra = sum(max(0, hyp.get(k, 0) - ref.get(k, 0)) for k in keys)
    diff = sum(abs(hyp.get(k, 0) - ref.get(k, 0)) for k in keys)
    return extra, diff


def copied(segments: list[str], ref: list[str]) -> int:
    """Segments with a 5-word run of the prompt that the reading does not contain."""
    ref_5 = {tuple(ref[i : i + 5]) for i in range(len(ref) - 4)}
    n = 0
    for seg in segments:
        t = normalize(seg).split()
        if any(tuple(t[i : i + 5]) in _PROMPT_5 - ref_5 for i in range(len(t) - 4)):
            n += 1
    return n


def base_spec(name: str):
    return next((s for s in MODELS if s.name == name.split("+")[0]), None)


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
    rt, ht = count_phrases(ref, TERMS), count_phrases(hyp, TERMS)
    rn, hn = count_phrases(ref, NEGATIONS), count_phrases(hyp, NEGATIONS)
    pol = [*POLARITY, *POLARITY.values()]
    rp, hp = count_phrases(ref, pol), count_phrases(hyp, pol)
    flips = sum(
        min(max(0, rp.get(neg, 0) - hp.get(neg, 0)), max(0, hp.get(pos, 0) - rp.get(pos, 0)))
        for neg, pos in POLARITY.items()
    )
    row = {
        "w_err": m.substitutions + m.deletions + m.insertions,
        "w_tot": len(ref),
        "c_err": c.substitutions + c.deletions + c.insertions,
        "c_tot": c.hits + c.substitutions + c.deletions,
        "ins_err": m.insertions,
        "ins_tot": len(ref),
        "tfp_err": excess(rt, ht)[0],
        "tfp_tot": sum(rt.values()),
        "neg_err": excess(rn, hn)[1],
        "neg_tot": sum(rn.values()),
        "flip_err": flips,
        "flip_tot": sum(rp.get(neg, 0) for neg in POLARITY),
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

    names = [s.name for s in MODELS]
    names += sorted(
        p.stem for p in (work / "hyp").glob("*+*.jsonl") if base_spec(p.stem) is not None
    )
    summary, per_file = [], []
    for name in names:
        spec = base_spec(name)
        assert spec is not None
        run_path = work / "runs" / f"{name}.json"
        run = json.loads(run_path.read_text(encoding="utf-8")) if run_path.exists() else {}
        hyp_path = work / "hyp" / f"{name}.jsonl"
        if run.get("status") != "ok" or not hyp_path.exists():
            summary.append(
                {
                    "model": name,
                    "params": spec.params,
                    "status": run.get("status", "not run"),
                    "error": run.get("error", ""),
                }
            )
            continue
        with open(hyp_path, encoding="utf-8") as f:
            hyp_rows = {j["id"]: j for j in map(json.loads, f)}
        hyps = {cid: j["hyp"] for cid, j in hyp_rows.items()}
        rows = []
        n_copy = 0
        for cid, r in refs.items():
            s = score_one(r["reference"], hyps.get(cid, ""))
            rows.append(s)
            segs = hyp_rows.get(cid, {}).get("segments") or [hyps.get(cid, "")]
            n_copy += copied(segs, normalize(r["reference"]).split())
            per_file.append(
                {
                    "model": name,
                    "id": cid,
                    "type": r["type"],
                    "wer": round(s["w_err"] / s["w_tot"], 4),
                    "num_er": round(s["num_err"] / max(s["num_tot"], 1), 4),
                    "hyp_norm": normalize(hyps.get(cid, "")),
                }
            )
        wl, wh = ci(rows, "w")
        nl, nh = ci(rows, "num")
        # latency (run.py writes per-segment decode seconds since round 2)
        seg_s = sorted(s for j in hyp_rows.values() for s in j.get("seg_s", []))
        file_s = [sum(j["seg_s"]) for j in hyp_rows.values() if j.get("seg_s")]
        lat = {}
        if seg_s:
            lat = {
                "seg_p50_s": round(seg_s[len(seg_s) // 2], 3),
                "seg_p95_s": round(seg_s[min(len(seg_s) - 1, int(0.95 * len(seg_s)))], 3),
                "seg_max_s": round(seg_s[-1], 3),
                "file_mean_s": round(sum(file_s) / len(file_s), 2),
            }
        noise_path = work / "hyp" / "noise" / f"{name}.jsonl"
        noise_words = noise_any = noise_n = None
        if noise_path.exists():
            with open(noise_path, encoding="utf-8") as f:
                nz = [len(normalize(j["hyp"]).split()) for j in map(json.loads, f)]
            if nz:
                noise_words, noise_any, noise_n = sum(nz), sum(w > 0 for w in nz), len(nz)
        summary.append(
            {
                "model": name,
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
                "ins": round(rate(rows, "ins"), 4),
                "term_fp": round(rate(rows, "tfp"), 4),
                "neg_er": round(rate(rows, "neg"), 4),
                "neg_flips": sum(r["flip_err"] for r in rows),
                "negations": sum(r["flip_tot"] for r in rows),
                "copy_segments": n_copy,
                "noise_words": noise_words,
                "noise_clips_with_text": f"{noise_any}/{noise_n}" if noise_n else "",
                "rtf": run["rtf"],
                "gpu_mb": run["gpu_mb"],
                "ram_mb": run["ram_mb"],
                "load_s": run["load_s"],
                **lat,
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
        f"{'model':<40}{'WER':>7}{'NumER':>7}{'TermER':>7}{'TR':>6}{'Ins':>6}{'TermFP':>7}"
        f"{'NegER':>7}{'Flip':>7}{'Copy':>5}{'Noise':>11}{'RTF':>7}"
    )
    for s in ok:
        noise = (
            f"{s['noise_words']}w {s['noise_clips_with_text']}"
            if s["noise_words"] is not None
            else "-"
        )
        print(
            f"{s['model']:<40}{s['wer']:>7.1%}{s['num_er']:>7.1%}{s['term_er']:>7.1%}"
            f"{s['tr_acc']:>6.0%}{s['ins']:>6.1%}{s['term_fp']:>7.1%}{s['neg_er']:>7.1%}"
            f"{s['neg_flips']:>3}/{s['negations']:<3}{s['copy_segments']:>5}{noise:>11}{s['rtf']:>7.3f}"
        )
    for s in summary:
        if s["status"] != "ok":
            print(f"{s['model']:<28}{s['status']} {s.get('error', '')}")


if __name__ == "__main__":
    main()
