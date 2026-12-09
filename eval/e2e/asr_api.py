"""Transcribe the benchmark recordings with cloud ASR APIs (KPI benchmark, round 1: free tiers).

Usage (project venv):
  uv run --all-extras python eval/e2e/asr_api.py --work-dir <bench>/work-app-r2 \
      --only groq:whisper-large-v3+glossary deepgram:nova-3+keyterms

Each recording is sent whole, once, as the app would after the physician stops (batch mode).
The transcript is written in the ASR benchmark's own format, so the existing scorers read it:

  <work>/hyp/<name>.jsonl   {"id", "hyp", "segments": [hyp], "seg_s": [seconds], "usage"}
  <work>/runs/<name>.json   {"status": "ok", "audio_s", "decode_s", ...}

``name`` is the pipeline id with ":" replaced by "_" (``groq_whisper-large-v3+glossary``); the
entries are registered in eval/asr/models.py (backend "api") so eval/asr/score.py scores them.

Pipelines, ``<provider>:<model>[+variant]``:

  groq:<model>              OpenAI-style /audio/transcriptions; +glossary sends the app's
                            Whisper glossary prompt (biasing.GLOSSARY_PROMPT)
  elevenlabs:<model_id>     /v1/speech-to-text; +keyterms sends the app's hotwords
  deepgram:<model>          /v1/listen; +keyterms sends the app's hotwords (keyterm prompting)
  gemini:<model>            generateContent with the audio inline and a transcription
                            instruction; +glossary adds the glossary to the instruction

Keys come from .env (V2R_GROQ_API_KEY, V2R_ELEVENLABS_API_KEY, V2R_DEEPGRAM_API_KEY,
V2R_GEMINI_API_KEY) and are never written anywhere. Only synthetic recordings are sent: free
tiers may keep the data. Resumable: recordings already in the hyp file are skipped. A quota or
rate-limit answer, or a network error, is waited out a few times; one that does not pass stops
that pipeline (status "partial").
"""

import argparse
import base64
import json
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx
from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.adapters.asr.biasing import GLOSSARY_PROMPT, HOTWORDS  # noqa: E402

KEYS = {
    "groq": "V2R_GROQ_API_KEY",
    "elevenlabs": "V2R_ELEVENLABS_API_KEY",
    "deepgram": "V2R_DEEPGRAM_API_KEY",
    "gemini": "V2R_GEMINI_API_KEY",
}
WAITS = 6  # 429/503 answers waited out per recording before the pipeline stops
GEMINI_INSTRUCTION = (
    "Chép lại nguyên văn lời đọc tiếng Việt trong đoạn ghi âm siêu âm tuyến giáp này. "
    "Chỉ trả về văn bản đã nghe, không thêm, không sửa, không giải thích. "
    "Viết số bằng chữ số như người đọc nói."
)


class QuotaError(RuntimeError):
    """The provider refuses more requests for now (quota or rate limit)."""


def pipeline_name(pipeline: str) -> str:
    """File-safe name of a pipeline id (``groq:whisper-large-v3`` -> ``groq_whisper-large-v3``)."""
    return pipeline.replace(":", "_")


def parse(pipeline: str) -> tuple[str, str, str]:
    """(provider, model, variant) of ``<provider>:<model>[+variant]``."""
    provider, rest = pipeline.split(":", 1)
    model, _, variant = rest.partition("+")
    return provider, model, variant


def keyterms(limit: int) -> list[str]:
    """The app's hotwords in lower case, longest first (most specific), at most ``limit``."""
    terms = sorted({h.lower() for h in HOTWORDS}, key=lambda t: (-len(t.split()), t))
    return terms[:limit]


def _check(r: httpx.Response) -> httpx.Response:
    if r.status_code in (429, 503):
        raise QuotaError(f"HTTP {r.status_code}")
    if r.status_code >= 400:
        raise RuntimeError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r


def groq(key: str, model: str, variant: str) -> Callable[[bytes], tuple[str, dict]]:
    def call(audio: bytes) -> tuple[str, dict]:
        data = {"model": model, "language": "vi", "temperature": "0", "response_format": "json"}
        if variant == "glossary":
            data["prompt"] = GLOSSARY_PROMPT
        r = _check(
            httpx.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": f"Bearer {key}"},
                files={"file": ("audio.wav", audio, "audio/wav")},
                data=data,
                timeout=300,
            )
        )
        return r.json()["text"].strip(), {}

    return call


def elevenlabs(key: str, model: str, variant: str) -> Callable[[bytes], tuple[str, dict]]:
    def call(audio: bytes) -> tuple[str, dict]:
        data: dict[str, str | list[str]] = {
            "model_id": model,
            "language_code": "vi",
            "tag_audio_events": "false",
            "diarize": "false",
        }
        if variant == "keyterms":
            data["keyterms"] = keyterms(100)
        r = _check(
            httpx.post(
                "https://api.elevenlabs.io/v1/speech-to-text",
                headers={"xi-api-key": key},
                files={"file": ("audio.wav", audio, "audio/wav")},
                data=data,
                timeout=300,
            )
        )
        return r.json()["text"].strip(), {}

    return call


def deepgram(key: str, model: str, variant: str) -> Callable[[bytes], tuple[str, dict]]:
    def call(audio: bytes) -> tuple[str, dict]:
        params: list[tuple[str, str]] = [("model", model), ("language", "vi")]
        if variant == "keyterms":
            params += [("keyterm", t) for t in keyterms(100)]
        r = _check(
            httpx.post(
                "https://api.deepgram.com/v1/listen",
                params=params,
                headers={"Authorization": f"Token {key}", "Content-Type": "audio/wav"},
                content=audio,
                timeout=300,
            )
        )
        alt = r.json()["results"]["channels"][0]["alternatives"][0]
        return alt["transcript"].strip(), {}

    return call


def gemini(key: str, model: str, variant: str) -> Callable[[bytes], tuple[str, dict]]:
    instruction = GEMINI_INSTRUCTION
    if variant == "glossary":
        instruction += f" Thuật ngữ có thể gặp: {GLOSSARY_PROMPT}"

    def call(audio: bytes) -> tuple[str, dict]:
        body = {
            "contents": [
                {
                    "parts": [
                        {"text": instruction},
                        {
                            "inline_data": {
                                "mime_type": "audio/wav",
                                "data": base64.b64encode(audio).decode(),
                            }
                        },
                    ]
                }
            ],
            "generationConfig": {"temperature": 0},
        }
        r = _check(
            httpx.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": key},
                json=body,
                timeout=300,
            )
        )
        j = r.json()
        parts = j["candidates"][0]["content"]["parts"]
        text = " ".join(p.get("text", "") for p in parts).strip()
        u = j.get("usageMetadata", {})
        usage = {
            "prompt_tokens": u.get("promptTokenCount"),
            "output_tokens": u.get("candidatesTokenCount"),
            "thoughts_tokens": u.get("thoughtsTokenCount"),
            "audio_tokens": next(
                (
                    d.get("tokenCount")
                    for d in u.get("promptTokensDetails", [])
                    if d.get("modality") == "AUDIO"
                ),
                None,
            ),
        }
        return text, usage

    return call


PROVIDERS = {"groq": groq, "elevenlabs": elevenlabs, "deepgram": deepgram, "gemini": gemini}


def run(pipeline: str, work: Path, raw: Path, env: dict, only_ids: set[str] | None) -> None:
    provider, model, variant = parse(pipeline)
    key = env.get(KEYS[provider]) or ""
    name = pipeline_name(pipeline)
    if not key:
        print(f"[{name}] skipped: {KEYS[provider]} is empty")
        return
    call = PROVIDERS[provider](key, model, variant)
    with open(work / "manifest.jsonl", encoding="utf-8") as f:
        recs = [json.loads(line) for line in f]
    if only_ids:
        recs = [r for r in recs if r["id"] in only_ids]
    hyp_path = work / "hyp" / f"{name}.jsonl"
    done: set[str] = set()
    if hyp_path.exists():
        with open(hyp_path, encoding="utf-8") as f:
            done = {json.loads(line)["id"] for line in f}
    todo = [r for r in recs if r["id"] not in done]
    print(f"[{name}] {len(done)} done, {len(todo)} to run", flush=True)
    status = "ok"
    error = ""
    with open(hyp_path, "a", encoding="utf-8") as out:
        for n, r in enumerate(todo, 1):
            audio = (raw / f"{r['id']}.wav").read_bytes()
            for attempt in range(WAITS):
                try:
                    t0 = time.perf_counter()
                    text, usage = call(audio)
                    secs = time.perf_counter() - t0
                    break
                except (QuotaError, httpx.TransportError) as e:  # rate limit, or the network
                    pause = 20 * (attempt + 1)
                    print(f"  [{name}] {r['id']}: {e}, waiting {pause}s", flush=True)
                    time.sleep(pause)
                except (RuntimeError, httpx.HTTPError, KeyError, IndexError) as e:
                    status, error = "partial", f"{r['id']}: {type(e).__name__}: {e}"[:400]
                    break
            else:
                status, error = "partial", f"{r['id']}: still rate limited or out of quota"
            if status != "ok":
                print(f"  [{name}] stopped: {error}", flush=True)
                break
            row = {
                "id": r["id"],
                "hyp": text,
                "segments": [text],
                "seg_s": [round(secs, 3)],
                "attempts": attempt + 1,  # failed attempts are not in seg_s: see the report
                "audio_s": r["duration"],
                "usage": usage,
            }
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
            out.flush()
            if n % 10 == 0 or n == len(todo):
                print(f"  [{name}] {n}/{len(todo)} last {secs:.1f}s", flush=True)
    with open(hyp_path, encoding="utf-8") as f:
        rows = [json.loads(line) for line in f]
    if status == "ok" and len(rows) < len(recs):
        status = "partial"
    run_info = {
        "model": name,
        "status": "ok" if rows else status,
        "complete": status == "ok",
        "error": error,
        "device": "api",
        "compute_type": "api",
        "load_s": 0,
        "decode_s": round(sum(x["seg_s"][0] for x in rows), 1),
        "audio_s": round(sum(x["audio_s"] for x in rows), 1),
        "files": len(rows),
        "gpu_mb": 0,
        "ram_mb": 0,
    }
    run_info["rtf"] = round(run_info["decode_s"] / max(run_info["audio_s"], 1), 4)
    (work / "runs").mkdir(exist_ok=True)
    (work / "runs" / f"{name}.json").write_text(json.dumps(run_info, indent=1), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", required=True, help="ASR bench work dir (app cuts manifest)")
    ap.add_argument("--raw-dir", help="whole recordings (default: <work>/../raw16k)")
    ap.add_argument("--only", nargs="+", required=True, help="pipelines, see the docstring")
    ap.add_argument("--ids", nargs="*", help="recording ids only (smoke test)")
    a = ap.parse_args()
    work = Path(a.work_dir)
    raw = Path(a.raw_dir) if a.raw_dir else work.parent / "raw16k"
    env = {**dotenv_values(ROOT / ".env")}
    for p in a.only:
        run(p, work, raw, env, set(a.ids) if a.ids else None)


if __name__ == "__main__":
    main()
