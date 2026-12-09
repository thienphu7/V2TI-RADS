"""Measure the cloud pipeline through the running app: the KPI benchmark's pick, confirmed in place.

Usage (project venv), against an app started with V2T_ASR_MODES=accurate, the OpenAI SLM and, for
this local measurement only, V2T_AUTH_REQUIRED=false on 127.0.0.1:
  uv run --all-extras python eval/e2e/replay_app.py --url http://127.0.0.1:8765 \
      --work-dir <bench>/work-app-r2 --out eval/results/e2e/app

Per test-split recording, exactly as a physician's browser does:

1. create a case, open the dictation WebSocket, send the recording's 16 kHz PCM16 in 100 ms
   chunks, then ``stop``;
2. wait for ``stopped`` (the ASR API has answered and the lines are stored), then poll the case
   until its SLM state is ``ready`` or ``error``;
3. score the case's ``extraction`` (the draft the physician sees) as run_e2e does.

Latency = seconds from ``stop`` to the SLM answer, as the physician waits (the audio is sent
faster than real time; the cloud mode only reads it after the stop). Cost = ASR list price for
the recording's length; the SLM's tokens are not reported by the app, so its cost is not
included (about 14 ₫ a case in the benchmark).
Writes <out>/app_per_case.csv and <out>/app_summary.csv and prints the summary.
"""

import argparse
import asyncio
import csv
import json
import statistics
import time
import wave
from pathlib import Path

import httpx
import websockets
from run_e2e import (
    CASES,
    PRICES,
    asr_cost_vnd,
    boot_ci,
    edits_of,
    pctl,
)
from score import score_case

CHUNK = 3200  # 100 ms of 16 kHz PCM16, what the browser sends
ASR_PRICE = "elevenlabs_scribe_v2_medical+keyterms"
POLL_S = 0.25
WAIT_S = 180.0


async def dictate(url: str, rid: str, pcm: bytes) -> tuple[float, float, list[dict]]:
    """Send one recording and stop: the time of the stop, seconds to ``stopped``, the messages."""
    ws_url = url.replace("http", "ws", 1) + f"/api/v1/reports/{rid}/dictation"
    messages: list[dict] = []
    async with websockets.connect(ws_url, max_size=None) as ws:
        first = json.loads(await ws.recv())
        if first.get("state") != "listening":
            raise RuntimeError(f"dictation did not start: {first}")
        for i in range(0, len(pcm), CHUNK):
            await ws.send(pcm[i : i + CHUNK])
        t0 = time.perf_counter()
        await ws.send(json.dumps({"type": "stop"}))
        while True:
            msg = json.loads(await asyncio.wait_for(ws.recv(), WAIT_S))
            messages.append(msg)
            if msg.get("type") == "state" and msg.get("state") == "stopped":
                return t0, time.perf_counter() - t0, messages


def wait_slm(http: httpx.Client, rid: str, t0: float) -> tuple[dict, float]:
    """The case once its SLM answered, and the seconds since ``t0``."""
    while time.perf_counter() - t0 < WAIT_S:
        view = http.get(f"/api/v1/reports/{rid}").json()
        if view["slm"]["state"] in ("ready", "error", "off"):
            return view, time.perf_counter() - t0
        time.sleep(POLL_S)
    raise TimeoutError(f"SLM never answered for {rid}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8765")
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--raw-dir", help="whole recordings (default: <work>/../raw16k)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, help="first N cases only (smoke test)")
    ap.add_argument("--patient", default="p-demo-01", help="a patient of the app's demo seed")
    a = ap.parse_args()
    work, out = Path(a.work_dir), Path(a.out)
    raw = Path(a.raw_dir) if a.raw_dir else work.parent / "raw16k"
    out.mkdir(parents=True, exist_ok=True)
    prices = json.loads(PRICES.read_text(encoding="utf-8"))
    with open(CASES, encoding="utf-8") as f:
        cases = {j["id"]: j for j in map(json.loads, f)}
    with open(work / "manifest.jsonl", encoding="utf-8") as f:
        ids = [j["id"] for j in map(json.loads, f) if cases[j["id"]]["split"] == "test"]
    ids = ids[: a.limit]

    rows = []
    with httpx.Client(base_url=a.url, timeout=30) as http:
        # what the UI does when the physician picks "Tối ưu" (ElevenLabs, ADR 0011)
        http.put("/api/v1/asr/active-engine", json={"mode": "accurate"}).raise_for_status()
        for n, cid in enumerate(ids, 1):
            with wave.open(str(raw / f"{cid}.wav"), "rb") as w:
                assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 16000)
                pcm = w.readframes(w.getnframes())
            audio_s = len(pcm) / 32000
            r = http.post(
                "/api/v1/reports", json={"patient_id": a.patient, "template_id": "nodule"}
            )
            r.raise_for_status()
            rid = r.json()["id"]
            t_stop, asr_s, messages = asyncio.run(dictate(a.url, rid, pcm))
            view, total_s = wait_slm(http, rid, t_stop)
            states = [m["state"] for m in messages if m.get("type") == "state"]
            errors = [m.get("code") for m in messages if m.get("type") == "error"]
            gold = cases[cid]["gold"]
            contract = json.dumps(view["extraction"], ensure_ascii=False)
            n_edit, n_slots, n_filled = edits_of(gold, contract)
            _, crit = score_case(gold, contract)
            row = {
                "id": cid,
                "audio_s": round(audio_s, 1),
                "lines": len(view["transcript"]),
                "asr_states": "/".join(states),
                "asr_errors": ";".join(e for e in errors if e),
                "slm_state": view["slm"]["state"],
                "edits": n_edit,
                "slots": n_slots,
                "filled": n_filled,
                "edit_rate": round(n_edit / n_slots, 4),
                "asr_after_stop_s": round(asr_s, 2),
                "latency_s": round(total_s, 2),
                "asr_cost_vnd": round(asr_cost_vnd(ASR_PRICE, {"audio_s": audio_s}, prices), 1),
                "critical": "; ".join(crit),
            }
            rows.append(row)
            print(f"[{n}/{len(ids)}] {json.dumps(row, ensure_ascii=False)}", flush=True)

    edits = [r["edit_rate"] for r in rows]
    strict = [r["edits"] / max(r["filled"], 1) for r in rows]
    lat = [r["latency_s"] for r in rows]
    cost = [r["asr_cost_vnd"] for r in rows]
    lo, hi = boot_ci(edits)
    summary = {
        "pipeline": "app: cloud ElevenLabs scribe_v2_medical+keyterms, gpt-6-luna low, SLM sole",
        "cases": len(rows),
        "asr_fallbacks": sum("fallback" in r["asr_states"] for r in rows),
        "slm_errors": sum(r["slm_state"] != "ready" for r in rows),
        "edit_rate": round(statistics.fmean(edits), 4),
        "edit_ci_lo": round(lo, 4),
        "edit_ci_hi": round(hi, 4),
        "edit_rate_filled": round(statistics.fmean(strict), 4),
        "no_critical": sum(not r["critical"] for r in rows),
        "asr_after_stop_p95_s": round(pctl([r["asr_after_stop_s"] for r in rows], 0.95), 2),
        "latency_p50_s": round(pctl(lat, 0.5), 2),
        "latency_p95_s": round(pctl(lat, 0.95), 2),
        "asr_cost_p95_vnd": round(pctl(cost, 0.95), 1),
    }
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    for name, data in (("app_per_case", rows), ("app_summary", [summary])):
        with open(out / f"{name}.csv", "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(data[0]))
            w.writeheader()
            w.writerows(data)


if __name__ == "__main__":
    main()
