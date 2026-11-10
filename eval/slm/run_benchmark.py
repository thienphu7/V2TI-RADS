"""Run SLMs through a local Ollama server on the extraction benchmark.

Same conditions for every model: Q4_K_M weights, same system prompt and few-shot turns,
JSON-schema constrained decoding (Ollama `format`), temperature 0, fixed seed and context.
Prompt, schema, few-shot turns and options are fixed by prompt.py (PROMPT_VERSION).

Prediction files are named <model>__<layer>__<PROMPT_VERSION>__<weights digest>.jsonl, so a
changed prompt or re-pulled weights never append to an old run. Results are written per case:
an interrupted run resumes where it stopped, and a case that failed because Ollama was stopped
or unreachable is run again (only timeouts and malformed answers count as the model's result).

Usage:
  uv run --all-extras python eval/slm/run_benchmark.py --check --all     # preflight only
  uv run --all-extras python eval/slm/run_benchmark.py --models qwen3:4b --layer clean
  uv run --all-extras python eval/slm/run_benchmark.py --all --layer asr:phowhisper-large
"""

import argparse
import json
import sys
import time
from pathlib import Path

import httpx
import jsonschema

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prompt import (
    CASES,
    FEW_SHOT,
    FEW_SHOT_IDS,
    OPTIONS,
    PROMPT_VERSION,
    ROOT,
    SCHEMA,
    SYSTEM,
    expected_cases,
    is_final,
)

from app.ontology import get_ontology
from app.ontology.export import stale_files

MODELS = ROOT / "eval/slm/models.json"
PRED_DIR = ROOT / "eval/results/slm/predictions"


class OllamaDownError(RuntimeError):
    """Ollama stopped answering; nothing about the model can be concluded."""


class ModelNotRunError(RuntimeError):
    """Ollama answered with a server error for this model (e.g. not enough memory to load it)."""


def case_input(c: dict, layer: str) -> str | None:
    """Text the model reads for this layer, or None when the case has no such input."""
    if layer == "clean":
        return c["input"]
    engine = layer.split(":", 1)[1]
    return c["asr"].get(engine)


def pulled_models(client: httpx.Client) -> dict[str, str]:
    """Pulled model tag -> weights digest."""
    out = {}
    for m in client.get("/api/tags").json().get("models", []):
        out[m["name"]] = m["digest"]
        out.setdefault(m.get("model", m["name"]), m["digest"])
    return out


def server_info(client: httpx.Client, model: str) -> dict:
    """Weights size, quantization and VRAM footprint reported by Ollama."""
    info: dict = {}
    show = client.post("/api/show", json={"model": model}).json()
    details = show.get("details", {})
    info["params"] = details.get("parameter_size")
    info["quant"] = details.get("quantization_level")
    for m in client.get("/api/ps").json().get("models", []):
        if m["name"] == model or m.get("model") == model:
            info["size_mb"] = round(m["size"] / 2**20)
            info["vram_mb"] = round(m.get("size_vram", 0) / 2**20)
    return info


def prediction_file(model: str, layer: str, digest: str) -> Path:
    """Where the predictions of one model, layer, prompt version and weights go."""
    safe = model.replace(":", "_").replace("/", "_")
    return PRED_DIR / f"{safe}__{layer.replace(':', '_')}__{PROMPT_VERSION}__{digest[:12]}.jsonl"


def finished_ids(path: Path) -> set[str]:
    """Cases whose latest record is the model's own result."""
    latest: dict[str, dict] = {}
    if path.exists():
        for line in path.read_text("utf-8").splitlines():
            if line.strip():
                rec = json.loads(line)
                latest[rec["id"]] = rec
    return {i for i, rec in latest.items() if is_final(rec)}


def ask(client: httpx.Client, model: str, text: str) -> dict:
    """One extraction call; raises OllamaDownError when the server itself fails."""
    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM},
            *FEW_SHOT,
            {"role": "user", "content": f"Lời bác sĩ:\n{text}"},
        ],
        "format": SCHEMA,
        "stream": False,
        "think": False,
        "keep_alive": "30m",
        "options": OPTIONS,
    }
    try:
        r = client.post("/api/chat", json=body)
        if r.status_code == 400 and "think" in r.text:  # model has no thinking switch
            body.pop("think")
            r = client.post("/api/chat", json=body)
        if r.status_code >= 500:
            raise ModelNotRunError(f"HTTP {r.status_code}: {r.text[:300]}")
        r.raise_for_status()
        j = r.json()
        return {
            "output": j["message"]["content"],
            "error": None,
            "prompt_tokens": j.get("prompt_eval_count"),
            "output_tokens": j.get("eval_count"),
            "load_s": round(j.get("load_duration", 0) / 1e9, 2),
            "gen_s": round(j.get("eval_duration", 0) / 1e9, 2),
        }
    except httpx.TimeoutException as e:  # the model generated for too long: its own failure
        return {"output": "", "error": f"ReadTimeout: {e}"[:500]}
    except (httpx.TransportError, httpx.HTTPStatusError) as e:
        raise OllamaDownError(f"{type(e).__name__}: {e}") from e
    except (KeyError, ValueError) as e:
        return {"output": "", "error": f"{type(e).__name__}: {e}"[:500]}


def run_model(client: httpx.Client, model: str, digest: str, cases: list[dict], layer: str) -> None:
    """Run one model over the test cases of one layer (resumable)."""
    out = prediction_file(model, layer, digest)
    out.parent.mkdir(parents=True, exist_ok=True)
    done = finished_ids(out)
    todo = [c for c in cases if c["id"] not in done and case_input(c, layer) is not None]
    print(f"[{model}] {layer} {PROMPT_VERSION}: {len(done)} done, {len(todo)} to run", flush=True)
    info: dict = {}
    with out.open("a", encoding="utf-8") as f:
        for n, c in enumerate(todo, 1):
            t0 = time.perf_counter()
            rec = ask(client, model, case_input(c, layer) or "")
            rec["latency_s"] = round(time.perf_counter() - t0, 2)
            if not info and not rec["error"]:
                info = server_info(client, model)
            rec.update(
                id=c["id"], model=model, layer=layer, prompt=PROMPT_VERSION, digest=digest, **info
            )
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            f.flush()
            if n % 10 == 0 or n == len(todo):
                print(f"  [{model}] {n}/{len(todo)} last {rec['latency_s']}s", flush=True)
    client.post("/api/generate", json={"model": model, "keep_alive": 0})  # free VRAM


def preflight(models: list[str], client: httpx.Client | None) -> tuple[list[str], list[str]]:
    """(problems that stop a run, notes) about generated files, gold, few-shot and Ollama."""
    problems, notes = [], []
    stale = stale_files(get_ontology())
    if stale:
        problems.append(f"files generated from the ontology are stale: {stale} (make ontology)")
    for c in CASES:
        try:
            jsonschema.validate(c["gold"], SCHEMA)
        except jsonschema.ValidationError as e:
            problems.append(f"gold {c['id']} no longer fits the ontology schema: {e.message}")
            break
    few = {c["id"] for c in CASES if c["split"] == "fewshot"}
    if not set(FEW_SHOT_IDS) <= few or len(FEW_SHOT_IDS) != 3:
        problems.append(f"few-shot pick {FEW_SHOT_IDS} is not 3 cases of the few-shot split")
    if client is not None:
        try:
            pulled = pulled_models(client)
        except httpx.HTTPError as e:
            problems.append(f"Ollama not reachable: {e}")
        else:
            missing = [m for m in models if m not in pulled]
            if missing:
                problems.append("not pulled: " + " ".join(missing) + " (ollama pull <tag>)")
    other = sorted(
        {p.name.split("__")[2] for p in PRED_DIR.glob("*.jsonl") if p.name.count("__") >= 3}
        - {PROMPT_VERSION}
    )
    if other:
        notes.append(f"predictions of other prompt versions exist (scored apart): {other}")
    notes.append(f"prompt {PROMPT_VERSION}, few-shot {FEW_SHOT_IDS}, options {OPTIONS}")
    return problems, notes


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*", default=[])
    ap.add_argument("--all", action="store_true", help="every model in models.json")
    ap.add_argument("--layer", default="clean", help="clean | asr:<engine>")
    ap.add_argument("--limit", type=int, help="first N test cases only (smoke test)")
    ap.add_argument("--host", default="http://localhost:11434")
    ap.add_argument("--check", action="store_true", help="preflight only, run nothing")
    a = ap.parse_args()
    models = a.models or (
        [m["tag"] for m in json.loads(MODELS.read_text("utf-8"))] if a.all else []
    )
    if not models and not a.check:
        raise SystemExit("no models: pass --models or --all")
    test = expected_cases(a.layer)[: a.limit]
    with httpx.Client(base_url=a.host, timeout=httpx.Timeout(900.0)) as client:
        problems, notes = preflight(models, client)
        for line in notes:
            print(f"note: {line}", flush=True)
        for line in problems:
            print(f"PROBLEM: {line}", flush=True)
        if problems or a.check:
            raise SystemExit(1 if problems else 0)
        pulled = pulled_models(client)
        for m in models:
            try:
                run_model(client, m, pulled[m], test, a.layer)
            except ModelNotRunError as e:
                print(f"[{m}] skipped, Ollama could not run it: {e}. Rerun to resume.", flush=True)
            except OllamaDownError as e:
                raise SystemExit(f"[{m}] stopped, Ollama failed: {e}. Rerun to resume.") from e


if __name__ == "__main__":
    main()
