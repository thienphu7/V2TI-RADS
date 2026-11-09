"""Score how the dictation VAD cuts the recordings (segment_app.py cuts, decoded by run.py).

Usage:
  python eval/asr/seg_score.py --raw-dir <bench>/raw16k --seg-dir <bench>/seg \
      [--model zipformer-30m-rnnt] [--out eval/results/asr-seg]

For every cut (a folder of seg-dir with manifest.jsonl and hyp/<model>.jsonl):

  WER / Del / Ins / NumER   text metrics on the decoded cut (score.py)
  MidLine    cuts inside a script line, per 100 lines: the reader pauses between report
             lines, so a cut inside one splits a finding over two segments
  MidNum     of those, cuts next to a number ("mười lăm | nhân mười hai")
  Missed     reference speech outside every utterance (lost before decoding), % of speech
  Empty      utterances with < 100 ms of reference speech (noise the VAD let through)
  Lag p50/p90  time from the end of the last reference speech in an utterance to the moment
             the session hands it to the engine (end-of-line latency)
  Clip       utterances whose start cuts into reference speech by more than 50 ms

The reference speech is Silero VAD on the clean recording (threshold 0.5, pauses >= 100 ms).
Silero being the reference favours the Silero detector a little on Missed / Empty / Clip; the
text metrics (WER, Del, MidLine) do not depend on it.
"""

import argparse
import csv
import json
from pathlib import Path

import jiwer
import numpy as np
import soundfile as sf
from faster_whisper.vad import VadOptions, get_speech_timestamps
from score import score_one
from textnorm import mark_positions, normalize

SR = 16000


def reference_speech(raw_dir: Path, ids: list[str], cache: Path) -> dict[str, list[list[float]]]:
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    opts = VadOptions(threshold=0.5, min_silence_duration_ms=100, speech_pad_ms=0)
    out = {}
    for cid in ids:
        audio = sf.read(raw_dir / f"{cid}.wav", dtype="float32")[0]
        out[cid] = [[t["start"] / SR, t["end"] / SR] for t in get_speech_timestamps(audio, opts)]
    cache.write_text(json.dumps(out), encoding="utf-8")
    return out


def overlap(spans: list[list[float]], s: float, e: float) -> float:
    return sum(max(0.0, min(e, b) - max(s, a)) for a, b in spans)


def ref_tokens(reference: str) -> tuple[list[str], list[int]]:
    """Normalized reference tokens and the script line each comes from."""
    toks, lines = [], []
    for k, line in enumerate(reference.splitlines()):
        t = normalize(line).split()
        toks += t
        lines += [k] * len(t)
    return toks, lines


def cut_positions(ref: list[str], segs: list[str]) -> list[int]:
    """Reference index where each segment after the first begins (via the word alignment)."""
    hyp_words = [normalize(s).split() for s in segs]
    flat = [w for ws in hyp_words for w in ws]
    if not flat:
        return []
    out = jiwer.process_words(" ".join(ref), " ".join(flat))
    to_ref = [0] * len(flat)
    for c in out.alignments[0]:
        for k in range(c.hyp_end_idx - c.hyp_start_idx):
            if c.type in ("equal", "substitute"):
                to_ref[c.hyp_start_idx + k] = c.ref_start_idx + k
            else:  # insertion: sits before ref_start_idx
                to_ref[c.hyp_start_idx + k] = c.ref_start_idx
    cuts, i = [], 0
    for ws in hyp_words[:-1]:
        i += len(ws)
        if i < len(flat):
            cuts.append(to_ref[i])
    return cuts


def read_jsonl(path: Path) -> list[dict]:
    with open(path, encoding="utf-8") as f:
        return [json.loads(x) for x in f]


def score_cut(d: Path, model: str, speech: dict[str, list[list[float]]]) -> dict:
    refs = read_jsonl(d / "manifest.jsonl")
    hyps = {j["id"]: j for j in read_jsonl(d / "hyp" / f"{model}.jsonl")}
    rows, mid, mid_num, n_lines = [], 0, 0, 0
    lags, clips, empty, n_utt, missed, total_sp, durs = [], 0, 0, 0, 0.0, 0.0, []
    for r in refs:
        cid = r["id"]
        h = hyps[cid]
        rows.append(score_one(r["reference"], h["hyp"]))
        toks, lines = ref_tokens(r["reference"])
        n_lines += len(set(lines))
        num = mark_positions(toks)["num"]
        for p in cut_positions(toks, h["segments"]):
            if 0 < p < len(toks) and lines[p - 1] == lines[p]:
                mid += 1
                mid_num += (p - 1) in num or p in num
        sp = speech[cid]
        total_sp += sum(b - a for a, b in sp)
        covered = sum(overlap(sp, s["start"], s["end"]) for s in r["segments"])
        missed += sum(b - a for a, b in sp) - covered
        for s in r["segments"]:
            n_utt += 1
            durs.append(s["end"] - s["start"])
            if overlap(sp, s["start"], s["end"]) < 0.1:
                empty += 1
                continue
            ends = [min(b, s["end"]) for a, b in sp if a < s["end"] and b > s["start"]]
            lags.append(s["closed"] - max(ends))
            if any(a < s["start"] - 0.05 < b for a, b in sp):
                clips += 1

    def rate(key: str) -> float:
        return sum(x[f"{key}_err"] for x in rows) / sum(x[f"{key}_tot"] for x in rows)

    dels = sum(x["w_tot"] for x in rows)
    return {
        "cut": d.name,
        "utterances": n_utt,
        "median_s": round(float(np.median(durs)), 1),
        "wer": round(rate("w"), 4),
        "ins": round(rate("ins"), 4),
        "num_er": round(rate("num"), 4),
        "term_er": round(rate("term"), 4),
        "midline_per100": round(100 * mid / n_lines, 1),
        "midnum_per100": round(100 * mid_num / n_lines, 1),
        "missed_pct": round(100 * missed / total_sp, 2),
        "empty": empty,
        "lag_p50": round(float(np.percentile(lags, 50)), 2),
        "lag_p90": round(float(np.percentile(lags, 90)), 2),
        "clipped": clips,
        "_ref_words": dels,
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True)
    ap.add_argument("--seg-dir", required=True)
    ap.add_argument("--model", default="zipformer-30m-rnnt")
    ap.add_argument("--out")
    a = ap.parse_args()
    seg = Path(a.seg_dir)
    cuts = sorted(p for p in seg.iterdir() if (p / "hyp" / f"{a.model}.jsonl").exists())
    ids = [j["id"] for j in read_jsonl(cuts[0] / "manifest.jsonl")]
    speech = reference_speech(Path(a.raw_dir), ids, seg / "reference_speech.json")
    res = [score_cut(d, a.model, speech) for d in cuts]
    print(
        f"{'cut':<20}{'utt':>5}{'med':>6}{'WER':>7}{'Ins':>6}{'NumER':>7}{'TermER':>7}"
        f"{'MidLine':>8}{'MidNum':>7}{'Missed':>7}{'Empty':>6}{'Lag50':>6}{'Lag90':>6}"
        f"{'Clip':>5}"
    )
    for r in res:
        print(
            f"{r['cut']:<20}{r['utterances']:>5}{r['median_s']:>6}{r['wer']:>7.1%}"
            f"{r['ins']:>6.1%}{r['num_er']:>7.1%}{r['term_er']:>7.1%}{r['midline_per100']:>8}"
            f"{r['midnum_per100']:>7}{r['missed_pct']:>6}%{r['empty']:>6}{r['lag_p50']:>6}"
            f"{r['lag_p90']:>6}{r['clipped']:>5}"
        )
    if a.out:
        out = Path(a.out)
        out.mkdir(parents=True, exist_ok=True)
        with open(out / f"seg_{a.model}.csv", "w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=[k for k in res[0] if not k.startswith("_")])
            w.writeheader()
            w.writerows([{k: v for k, v in r.items() if not k.startswith("_")} for r in res])


if __name__ == "__main__":
    main()
