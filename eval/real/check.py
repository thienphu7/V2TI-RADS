"""Score the app on simulated cases read aloud by a physician: rules, LLM, and the two merged.

The cases are not patients: each is a reading script built from public teaching material,
dictated in the app by a physician in their own voice. Each case in ``cases.jsonl.gpg``
(encrypted, see ``crypt.py``) keeps the script (``input``), what the ASR wrote (``asr``), the
LLM answer the app stored for that ASR text
(``llm``) and the gold extraction. No model is called, so a change to the rules or to the merge
is re-scored in a second:

    uv run --all-extras python eval/real/check.py

The rules are run on both the script (are the rules right?) and the ASR text (does the ASR cost
anything?); the LLM answer exists for the ASR text only. Critical errors are those of the SLM
benchmark (lobe size, nodule count, nodule size, dictated TI-RADS, lymph-node FNA), plus any
nodule whose computed TI-RADS differs from the gold's.
"""

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def load_cases() -> list[dict]:
    """The real cases, decrypted in memory (see eval/real/crypt.py); none without the key."""
    crypt = _load("real_crypt", ROOT / "eval/real/crypt.py")
    if not crypt.PLAIN.is_file() and not crypt.has_key():
        return []
    return [json.loads(x) for x in crypt.read_cases_text().splitlines() if x.strip()]


def run(case: dict) -> list[tuple[str, str, dict, list[str]]]:
    """(transcript, policy, per-field counts, critical errors) for one case."""
    policy = _load("merge_policy", ROOT / "eval/asr/merge_policy.py")
    score = policy.slm_score.score_case
    out = []
    layers = {"script": case["input"].splitlines(), **case.get("asr", {})}
    llm = next(iter(case.get("llm", {}).values()), None)
    for layer, lines in layers.items():
        names = ["rules"] if layer == "script" else ["rules", "llm", "llm+rules"]
        for name in names:
            if name != "rules" and llm is None:
                continue
            raw = policy.build(name, lines, llm)
            fields, crit = score(case["gold"], raw)
            out.append((layer, name, fields, crit))
    return out


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    cases = load_cases()
    if not cases:
        sys.exit("no key for eval/real/cases.jsonl.gpg (see eval/real/crypt.py)")
    for case in cases:
        print(f"## {case['id']} ({case.get('date', '')})")
        for layer, name, fields, crit in run(case):
            wrong = [k for k, (ok, n) in fields.items() if ok < n]
            verdict = "OK" if not crit else "; ".join(crit)
            print(f"- {layer:<28} {name:<10} critical: {verdict}")
            if wrong:
                print(f"  {'':<39} fields wrong: {', '.join(sorted(wrong))}")


if __name__ == "__main__":
    main()
