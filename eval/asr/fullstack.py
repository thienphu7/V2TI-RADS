"""Is ASR fine-tuning worth it? Oracle-repair study of the full ASR -> extraction pipeline.

Usage (project venv, Ollama running):
  uv run --all-extras python eval/asr/fullstack.py --work-dir <bench>/work-app-r2 \
      --asr gipformer1.5-68m+hotwords1.5 --llm qwen3.5:4b --out eval/results/fullstack

Question: if a domain fine-tune made the ASR right on the words that matter (domain terms,
numbers), how much better would the filled report be? Each recording's transcript is fed, as a
whole (batch mode, one call after the physician stops), to two extractors:

  rules  the app's rule-based extraction (extract -> merge -> to_contract), per utterance
  llm    the SLM benchmark's extraction call (same prompt, schema, few-shot, options)

Transcript variants, built in textnorm's spoken form (for alignment and WER), then put through
the app's number reader (itn) so every row reaches the extractors with digits:

  ref           normalized reading script (ceiling: perfect ASR)
  asr           the ASR output as decoded today
  asr+terms     asr, with every term error repaired from the reference (oracle)
  asr+terms+nums  both: roughly what a successful domain fine-tune targets

Repair: words are aligned to the reference (jiwer); every substituted/deleted chunk that touches a
term or number position of the reference is replaced by the reference words of that chunk, and
insertions next to it are dropped. The repaired words stay in the utterance where the ASR put
them, so the rule-based extractor still sees utterance boundaries.

Scoring: eval/slm/score.py `score_case` against the gold of each script (fields, tolerances and
critical errors as in the SLM benchmark). Results are cached per call in <out>/calls.jsonl, so an
interrupted run resumes.
"""

import argparse
import csv
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

import httpx
import jiwer

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "slm"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


textnorm = _load("asr_textnorm", ROOT / "eval/asr/textnorm.py")
slm_score = _load("slm_score", ROOT / "eval/slm/score.py")
runner = _load("slm_runner", ROOT / "eval/slm/run_benchmark.py")

from app.domain.common.extraction_result import SegmentInput  # noqa: E402
from app.domain.common.fields import merge  # noqa: E402
from app.domain.common.text import format_number, tokenize  # noqa: E402
from app.domain.tirads.dictation.extraction import extract  # noqa: E402
from app.domain.tirads.fields import TIRADS_REGISTRY  # noqa: E402
from app.services.reports import to_contract  # noqa: E402

CASES = ROOT / "eval/slm/data/cases.jsonl"
FIELDS = [
    "nodule_composition", "nodule_echogenicity", "nodule_shape", "nodule_margin",
    "nodule_echogenic_foci", "nodule_size", "lobe_size", "nodule_count", "physician_tirads",
    "e2e_tr",
]  # fmt: skip
VARIANTS = {
    "ref": None,
    "asr": set(),
    "asr+terms": {"term", "tr"},
    "asr+terms+nums": {"term", "tr", "num"},
}


def tokens_by_segment(segments: list[str]) -> tuple[list[str], list[int]]:
    toks, seg = [], []
    for i, s in enumerate(segments):
        t = textnorm.normalize(s).split()
        toks += t
        seg += [i] * len(t)
    return toks, seg


def repair(ref: list[str], hyp: list[str], hseg: list[int], kinds: set[str]) -> list[list[str]]:
    """Hypothesis utterances with the errors on `kinds` positions copied from the reference."""
    n_seg = (max(hseg) + 1) if hseg else 1
    out: list[list[str]] = [[] for _ in range(n_seg)]
    if not hyp:
        if kinds:
            out[0] = list(ref)  # nothing decoded: repairing everything is the only option
        return out
    pos = textnorm.mark_positions(ref)
    want = set().union(*(pos[k] for k in kinds)) if kinds else set()
    al = jiwer.process_words(" ".join(ref), " ".join(hyp)).alignments[0]
    fixed_ref = set()
    for c in al:
        if c.type in ("substitute", "delete") and want & set(range(c.ref_start_idx, c.ref_end_idx)):
            fixed_ref.update(range(c.ref_start_idx, c.ref_end_idx))
    for k, c in enumerate(al):
        seg_at = hseg[min(c.hyp_start_idx, len(hseg) - 1)]
        if c.type in ("equal",):
            for j in range(c.hyp_start_idx, c.hyp_end_idx):
                out[hseg[j]].append(hyp[j])
        elif c.type == "insert":
            # drop insertions that sit next to a repaired chunk (they are part of the same error)
            near = any(
                al[m].type in ("substitute", "delete")
                and fixed_ref & set(range(al[m].ref_start_idx, al[m].ref_end_idx))
                for m in (k - 1, k + 1)
                if 0 <= m < len(al)
            )
            if not near:
                for j in range(c.hyp_start_idx, c.hyp_end_idx):
                    out[hseg[j]].append(hyp[j])
        elif fixed_ref & set(range(c.ref_start_idx, c.ref_end_idx)):
            out[seg_at].extend(ref[c.ref_start_idx : c.ref_end_idx])
        elif c.type == "substitute":
            for j in range(c.hyp_start_idx, c.hyp_end_idx):
                out[hseg[j]].append(hyp[j])
        # an unrepaired delete adds nothing
    return out


def itn(text: str) -> str:
    """Spoken numbers back to digits with the app's own reader ("mười một chấm năm" -> "11.5").

    textnorm's spoken form is right for word alignment but not for extraction: an LLM given
    "mười một nhân mười một nhân năm tám" misreads sizes. A real pipeline would run this step
    between ASR and extraction, so every variant gets it.
    """
    return " ".join(
        format_number(t.value) if t.value is not None else t.text.replace("_", " ")
        for t in tokenize(text)
    )


def rules(segments: list[str]) -> str:
    ex = extract([SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(segments) if t])
    fields, ids = merge(ex, {}, TIRADS_REGISTRY)
    return json.dumps(to_contract(fields, ids).model_dump(mode="json"), ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--asr", default="gipformer1.5-68m+hotwords1.5")
    ap.add_argument("--llm", default="qwen3.5:4b")
    ap.add_argument("--out", default=str(ROOT / "eval/results/fullstack"))
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--no-llm", action="store_true")
    ap.add_argument("--limit", type=int)
    a = ap.parse_args()
    if sys.platform == "win32":  # keep the PC from idle sleep while this runs (released on exit)
        import ctypes

        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    work, out = Path(a.work_dir), Path(a.out)
    out.mkdir(parents=True, exist_ok=True)

    cases = {j["id"]: j for j in map(json.loads, CASES.read_text("utf-8").splitlines()) if j}
    manifest = [json.loads(x) for x in (work / "manifest.jsonl").read_text("utf-8").splitlines()]
    manifest = manifest[: a.limit]
    hyps = {
        j["id"]: j.get("segments") or [j["hyp"]]
        for j in map(json.loads, (work / "hyp" / f"{a.asr}.jsonl").read_text("utf-8").splitlines())
    }

    # transcripts per variant (list of utterances)
    texts: dict[str, dict[str, list[str]]] = defaultdict(dict)
    spoken: dict[str, dict[str, list[str]]] = defaultdict(dict)
    for m in manifest:
        cid = m["id"]
        ref = textnorm.normalize(m["reference"]).split()
        hyp, hseg = tokens_by_segment(hyps.get(cid, []))
        for v, kinds in VARIANTS.items():
            if kinds is None:
                lines = [textnorm.normalize(x) for x in m["reference"].splitlines() if x.strip()]
            else:
                lines = [" ".join(s) for s in repair(ref, hyp, hseg, kinds)]
            spoken[v][cid] = [x for x in lines if x]
            texts[v][cid] = [itn(x) for x in lines if x]
    with open(out / "transcripts.jsonl", "w", encoding="utf-8") as f:
        for v, d in texts.items():
            for cid, lines in d.items():
                f.write(json.dumps({"variant": v, "id": cid, "lines": lines}, ensure_ascii=False))
                f.write("\n")

    # WER of each variant against the normalized reference (sanity: repairs only lower it)
    wer = {}
    for v, d in spoken.items():
        refs = [textnorm.normalize(m["reference"]) for m in manifest]
        hs = [" ".join(d[m["id"]]) or "<empty>" for m in manifest]
        wer[v] = jiwer.wer(refs, hs)

    cache_path = out / f"calls__{a.asr}__{a.llm.replace(':', '_')}__itn.jsonl"
    cache: dict[tuple[str, str], str] = {}
    if cache_path.exists():
        for line in cache_path.read_text("utf-8").splitlines():
            try:
                j = json.loads(line)
            except ValueError:  # last line cut short by a shutdown: that call runs again
                continue
            if j.get("error") is None or j["error"].split(":")[0] in runner.FINAL_ERRORS:
                cache[(j["variant"], j["id"])] = j["output"]

    extractors = ["rules"] + ([] if a.no_llm else ["llm"])
    summary, per_case = [], []
    client = httpx.Client(base_url=a.host, timeout=600)
    with open(cache_path, "a", encoding="utf-8") as cf:
        for ext in extractors:
            for v in VARIANTS:
                tot: dict[str, list[int]] = defaultdict(lambda: [0, 0])
                clean = clean_no_tr = 0
                for n, m in enumerate(manifest, 1):
                    cid, lines = m["id"], texts[v][m["id"]]
                    if ext == "rules":
                        raw = rules(lines)
                    else:
                        if (v, cid) not in cache:
                            rec = runner.ask(client, a.llm, "\n".join(lines))
                            cache[(v, cid)] = rec["output"]
                            cf.write(
                                json.dumps({"variant": v, "id": cid, **rec}, ensure_ascii=False)
                            )
                            cf.write("\n")
                            cf.flush()
                            print(
                                f"  llm {v:<16}{n:>3}/{len(manifest)} gen {rec.get('gen_s')}s",
                                flush=True,
                            )
                        raw = cache[(v, cid)]
                    r, crit = slm_score.score_case(cases[cid]["gold"], raw)
                    for k, (ok, tt) in r.items():
                        tot[k][0] += ok
                        tot[k][1] += tt
                    clean += not crit
                    clean_no_tr += not [c for c in crit if "TI-RADS" not in c and "tirads" not in c]
                    per_case.append(
                        {"extractor": ext, "variant": v, "id": cid, "critical": "; ".join(crit)}
                    )
                row = {
                    "extractor": ext, "variant": v, "wer": round(wer[v], 4), "cases": len(manifest),
                    "no_critical": clean, "no_critical_ignoring_tr": clean_no_tr,
                }  # fmt: skip
                for k in FIELDS:
                    ok, tt = tot.get(k, (0, 0))
                    row[k] = round(ok / tt, 4) if tt else ""
                summary.append(row)
                acc = " ".join(
                    f"{k.replace('nodule_', '')[:6]}={row[k]:.2f}" for k in FIELDS if row[k] != ""
                )
                head = f"{ext:<6}{v:<16} WER {wer[v]:6.1%}  ok {clean:>2}/{len(manifest)}"
                print(f"{head}  (no TR {clean_no_tr:>2})  {acc}", flush=True)

    with open(
        out / f"summary__{a.asr}__{a.llm.replace(':', '_')}.csv",
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:
        w = csv.DictWriter(f, fieldnames=list(summary[0]))
        w.writeheader()
        w.writerows(summary)
    with open(
        out / f"per_case__{a.asr}__{a.llm.replace(':', '_')}.csv",
        "w",
        newline="",
        encoding="utf-8-sig",
    ) as f:
        w = csv.DictWriter(f, fieldnames=list(per_case[0]))
        w.writeheader()
        w.writerows(per_case)


if __name__ == "__main__":
    main()
