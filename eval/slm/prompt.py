"""Everything a model sees in the SLM benchmark, and the version that identifies it.

The system prompt and the JSON schema are generated from the ontology
(data/forms/tirads-acr-2017/ontology.yaml) by the same code the app uses, so the benchmark
measures exactly what the app would send. PROMPT_VERSION hashes the system prompt, the schema, the
few-shot turns and the decoding options: if any of them changes, runs go to new
prediction files and are scored separately, so results produced under different conditions
are never mixed.
"""

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.forms.tirads import get_ontology  # noqa: E402
from app.forms.tirads.artifacts import extraction_schema  # noqa: E402
from app.forms.tirads.prompt import system_prompt  # noqa: E402

CASES_PATH = ROOT / "eval/slm/data/cases.jsonl"
OPTIONS = {"temperature": 0, "seed": 0, "num_ctx": 8192, "num_predict": 3072}
# Errors that are the model's own result (it ran too long or answered garbage). Any other error
# (Ollama stopped, out of memory, ...) says nothing about the model and is retried on resume.
FINAL_ERRORS = ("ReadTimeout", "KeyError", "ValueError")

ONTOLOGY = get_ontology()
SCHEMA = extraction_schema(ONTOLOGY)
# evidence stays null to keep run time reasonable (see README, limitations)
SYSTEM = system_prompt(ONTOLOGY, "v2", evidence=False)


def load_cases() -> list[dict]:
    """All benchmark cases (test and few-shot splits)."""
    return [json.loads(x) for x in CASES_PATH.read_text("utf-8").splitlines() if x.strip()]


def few_shot_messages(cases: list[dict], ids: list[str]) -> list[dict]:
    """Few-shot examples as user/assistant turns."""
    by_id = {c["id"]: c for c in cases}
    msgs: list[dict] = []
    for i in ids:
        c = by_id[i]
        msgs.append({"role": "user", "content": f"Lời bác sĩ:\n{c['input']}"})
        msgs.append({"role": "assistant", "content": json.dumps(c["gold"], ensure_ascii=False)})
    return msgs


def pick_few_shot(cases: list[dict], k: int = 3) -> list[str]:
    """Deterministic few-shot pick from the few-shot split, covering the hardest case types."""
    want = ["nhiều nốt", "hạch", "viêm giáp + nốt", "nang", "1 nốt"]
    few = [c for c in cases if c["split"] == "fewshot"]
    out: list[str] = []
    for t in want:
        # the richest example of each type: most nodules
        pool = sorted(
            (c for c in few if c["type"] == t), key=lambda c: (-len(c["gold"]["nodules"]), c["id"])
        )
        if pool and len(out) < k:
            out.append(pool[0]["id"])
    return out


def is_final(rec: dict) -> bool:
    """Whether a prediction record is the model's result (success or a model failure)."""
    err = rec.get("error")
    return not err or str(err).startswith(FINAL_ERRORS)


CASES = load_cases()
FEW_SHOT_IDS = pick_few_shot(CASES)
FEW_SHOT = few_shot_messages(CASES, FEW_SHOT_IDS)
_DIGEST = hashlib.sha256(
    json.dumps(
        {"system": SYSTEM, "schema": SCHEMA, "few_shot": FEW_SHOT, "options": OPTIONS},
        sort_keys=True,
        ensure_ascii=False,
    ).encode("utf-8")
).hexdigest()[:8]
PROMPT_VERSION = f"onto{ONTOLOGY.ontology_version}-{_DIGEST}"


def expected_cases(layer: str) -> list[dict]:
    """Test cases that have an input for this layer (what a complete run covers)."""
    test = [c for c in CASES if c["split"] == "test"]
    if layer == "clean":
        return test
    engine = layer.split(":", 1)[1]
    return [c for c in test if c["asr"].get(engine)]
