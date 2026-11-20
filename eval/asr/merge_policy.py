"""Which source should fill the form: the rules, the LLM, or both, and in what order?

Re-scores the outputs of ``eval/asr/fullstack.py`` (no new model calls). For each transcript
variant and each case it builds the findings four ways and scores them with the SLM benchmark's
``score_case``:

  rules        the app's rule-based extraction alone
  llm          the LLM answer alone (one call on the whole dictation)
  rules+gaps   rules first, the LLM only fills what they left empty (the app before this change)
  llm+rules    the LLM first, the rules fill what it left empty (``merge_slm(slm_first=True)``)

Both merged policies go through the app's own ``merge_slm``, ``merge`` and ``to_contract``.

    uv run python eval/asr/merge_policy.py [--in eval/results/fullstack]
"""

import argparse
import importlib.util
import json
import sys
from collections import defaultdict
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


slm_score = _load("slm_score", ROOT / "eval/slm/score.py")

from app.domain.dictation.extraction import SegmentInput, extract  # noqa: E402
from app.domain.dictation.slm_merge import SlmSource, merge_slm  # noqa: E402
from app.domain.findings.fields import merge  # noqa: E402
from app.schemas.extraction import TiradsExtraction  # noqa: E402
from app.services.reports import to_contract  # noqa: E402

CASES = ROOT / "eval/slm/data/cases.jsonl"
POLICIES = ["rules", "llm", "rules+gaps", "llm+rules"]
FIELDS = [
    "nodule_composition", "nodule_echogenicity", "nodule_shape", "nodule_margin",
    "nodule_echogenic_foci", "nodule_size", "lobe_size", "nodule_count", "physician_tirads",
    "e2e_tr",
]  # fmt: skip


def build(policy: str, lines: list[str], llm_raw: str | None) -> str:
    """Contract JSON of one case under one policy."""
    if policy == "llm":
        return llm_raw or "{}"
    segments = [SegmentInput(id=f"s{i}", text=t) for i, t in enumerate(lines) if t]
    found = extract(segments)
    if policy != "rules" and llm_raw:
        try:
            answer = TiradsExtraction.model_validate_json(llm_raw)
        except ValidationError:
            answer = None  # the app keeps the rules when the answer breaks the contract
        if answer is not None:
            source = SlmSource(model="llm", segment_id=segments[-1].id)
            found, _ = merge_slm(found, answer, source, slm_first=policy == "llm+rules")
    fields, ids = merge(found, {})
    return json.dumps(to_contract(fields, ids).model_dump(mode="json"), ensure_ascii=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", default=str(ROOT / "eval/results/fullstack"))
    ap.add_argument("--calls", default="calls__gipformer1.5-68m+hotwords1.5__qwen3.5_4b__itn.jsonl")
    a = ap.parse_args()
    src = Path(a.src)
    cases = {j["id"]: j for j in map(json.loads, CASES.read_text("utf-8").splitlines()) if j}
    texts = [json.loads(x) for x in (src / "transcripts.jsonl").read_text("utf-8").splitlines()]
    llm: dict[tuple[str, str], str] = {}
    for line in (src / a.calls).read_text("utf-8").splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        llm[(j["variant"], j["id"])] = j.get("output") or ""

    variants = list(dict.fromkeys(t["variant"] for t in texts))
    print("| Policy | Transcript | No critical error | " + " | ".join(FIELDS) + " |")
    print("| --- " * (3 + len(FIELDS)) + "|")
    for policy in POLICIES:
        for v in variants:
            rows = [t for t in texts if t["variant"] == v]
            tot: dict[str, list[int]] = defaultdict(lambda: [0, 0])
            clean = 0
            for t in rows:
                raw = build(policy, t["lines"], llm.get((v, t["id"])))
                r, crit = slm_score.score_case(cases[t["id"]]["gold"], raw)
                for k, (ok, n) in r.items():
                    tot[k][0] += ok
                    tot[k][1] += n
                clean += not crit
            acc = [f"{tot[k][0] / tot[k][1]:.0%}" if tot[k][1] else "" for k in FIELDS]
            print(f"| {policy} | {v} | {clean}/{len(rows)} | " + " | ".join(acc) + " |")


if __name__ == "__main__":
    main()
