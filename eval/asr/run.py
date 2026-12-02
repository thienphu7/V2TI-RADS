"""Transcribe the prepared segments with one or more models.

Usage:
  python eval/asr/run.py --work-dir <dir> --models-dir <dir> [--only whisper-tiny ...]
      [--variant base|glossary|prev|glossary_prev|hotwords] [--hotwords-score 1.5]

Writes <work-dir>/hyp/<model>.jsonl ({"id", "hyp"} per recording) and
<work-dir>/runs/<model>.json (load time, decode time, RTF, peak VRAM / RAM).

Variants (biasing.py) bias the models toward the TI-RADS vocabulary: an initial prompt for
Whisper models, hotwords for Zipformer. Their output is named <model>+<variant>. When the
work dir has a noise.jsonl (segment_app.py), those clips are decoded too, into hyp/noise/.
"""

import argparse
import glob
import json
import os
import site
import subprocess
import threading
import time
from pathlib import Path

import psutil

# CUDA 12 / cuDNN 9 DLLs come from the nvidia-* pip wheels on Windows.
for d in glob.glob(os.path.join(site.getsitepackages()[-1], "nvidia", "*", "bin")):
    os.add_dll_directory(d)
    os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]

import soundfile as sf  # noqa: E402
from biasing import HOTWORDS_SCORE, whisper_prompt, write_bpe_vocab, write_hotwords  # noqa: E402
from models import MODELS, ModelSpec  # noqa: E402

# Biasing each stack supports (base = none). Whisper: initial_prompt; transducers: hotwords;
# MOSS: hotword hint in its instruction ("plain" = speaker-only prompt, no timestamps);
# Qwen3-ASR: the glossary as context.
VARIANTS = {
    "faster-whisper": ("glossary", "prev", "glossary_prev"),
    "zipformer": ("hotwords",),
    "sherpa-transducer": ("hotwords",),
    "moss": ("hotwords", "plain"),
    "qwen3-asr": ("glossary",),
}


def release_gpu() -> None:
    """Free the previous model's GPU memory, so the next model's VRAM baseline is idle.

    PyTorch keeps freed blocks in its cache; without this, models run after a torch model in
    the same process were measured against a baseline that still held the old weights.
    """
    import gc
    import sys

    gc.collect()
    if "torch" in sys.modules:
        torch = sys.modules["torch"]
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


class PeakMonitor:
    """Poll GPU memory (nvidia-smi) and process RSS while a model runs."""

    def __init__(self) -> None:
        self.gpu_base = self._gpu()
        self.gpu_peak = self.gpu_base
        self.ram_peak = 0
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._loop, daemon=True)

    @staticmethod
    def _gpu() -> int:
        try:
            out = subprocess.run(
                ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                check=True,
            )
            return int(out.stdout.split()[0])
        except (OSError, subprocess.CalledProcessError, ValueError, IndexError):
            return 0

    def _loop(self) -> None:
        proc = psutil.Process()
        while not self._stop.is_set():
            self.gpu_peak = max(self.gpu_peak, self._gpu())
            self.ram_peak = max(self.ram_peak, proc.memory_info().rss)
            self._stop.wait(0.3)

    def __enter__(self) -> "PeakMonitor":
        self._t.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._t.join()


def load(
    spec: ModelSpec,
    models_dir: Path,
    variant: str = "base",
    score: float = 1.5,
    work: Path = Path(),
):
    """Return a callable mapping (16 kHz float32 array, previous text) to text."""
    if spec.backend == "faster-whisper":
        from faster_whisper import WhisperModel

        local = models_dir / spec.source
        model = WhisperModel(
            str(local) if local.exists() else spec.source,
            device=spec.device,
            compute_type=spec.compute_type,
        )

        def transcribe(audio, prev=""):
            segs, _ = model.transcribe(
                audio,
                language="vi",
                task="transcribe",
                beam_size=5,
                condition_on_previous_text=False,
                vad_filter=False,
                without_timestamps=True,
                initial_prompt=whisper_prompt(variant, prev),
            )
            return " ".join(s.text.strip() for s in segs)

        return transcribe

    if spec.backend == "sherpa-transducer":  # round 2: a local folder from download.py
        import sherpa_onnx

        d = models_dir / spec.source
        int8 = spec.compute_type == "int8"

        def pick(part: str) -> str:
            files = sorted(d.glob(f"{part}*.onnx"), key=lambda p: ("int8" in p.name) != int8)
            return str(files[0])

        hot = {}
        if variant == "hotwords":
            # a source may be a subfolder (<model>/offline/fp32); bpe.model can sit higher up
            bpe = next(p / "bpe.model" for p in (d, *d.parents) if (p / "bpe.model").exists())
            (work / spec.name).mkdir(exist_ok=True)
            hw = write_hotwords(work / spec.name)  # upper case, like the app's models' tokens
            tok_file = d / "tokens.txt"
            tok = tok_file.read_text(encoding="utf-8") if tok_file.exists() else ""
            if sum(c.islower() for c in tok) > sum(c.isupper() for c in tok):
                hw.write_text(hw.read_text(encoding="utf-8").lower(), encoding="utf-8")
            hot = {
                "hotwords_file": str(hw),
                "hotwords_score": score,
                "modeling_unit": "bpe",
                "bpe_vocab": str(write_bpe_vocab(bpe, work / spec.name)),
            }
        rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=pick("encoder"),
            decoder=pick("decoder"),
            joiner=pick("joiner"),
            tokens=str(d / "tokens.txt" if (d / "tokens.txt").exists() else d / "config.json"),
            num_threads=4,
            sample_rate=16000,
            feature_dim=80,
            decoding_method="modified_beam_search",
            max_active_paths=4,
            **hot,
        )

        def transcribe(audio, prev=""):
            s = rec.create_stream()
            s.accept_waveform(16000, audio)
            rec.decode_stream(s)
            return s.result.text

        return transcribe

    if spec.backend == "onnx-asr":
        import onnx_asr
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 4  # same thread budget as the Zipformers
        model = onnx_asr.load_model(
            "nemo-conformer-ctc",
            models_dir / spec.source,
            quantization="int8" if spec.compute_type == "int8" else None,
            sess_options=opts,
            providers=["CPUExecutionProvider"],
        )

        def transcribe(audio, prev=""):
            return model.recognize(audio, sample_rate=16000)

        return transcribe

    if spec.backend in ("chunkformer", "qwen3-asr", "moss"):
        from torch_models import load_torch_model

        return load_torch_model(spec, models_dir / spec.source, variant)

    if spec.backend == "zipformer":
        import sherpa_onnx
        from huggingface_hub import snapshot_download

        d = Path(
            snapshot_download(spec.source, allow_patterns=["*.onnx", "config.json", "bpe.model"])
        )
        hot = {}
        if variant == "hotwords":  # the same files the app's Zipformer adapter writes
            hot = {
                "hotwords_file": str(write_hotwords(work)),
                "hotwords_score": score,
                "modeling_unit": "bpe",
                "bpe_vocab": str(write_bpe_vocab(d / "bpe.model", work)),
            }
        rec = sherpa_onnx.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder-epoch-20-avg-10.onnx"),
            decoder=str(d / "decoder-epoch-20-avg-10.onnx"),
            joiner=str(d / "joiner-epoch-20-avg-10.onnx"),
            tokens=str(d / "config.json"),  # the repo's tokens.txt, renamed upstream
            num_threads=4,
            sample_rate=16000,
            feature_dim=80,
            decoding_method="modified_beam_search",
            max_active_paths=4,
            **hot,
        )

        def transcribe(audio, prev=""):
            s = rec.create_stream()
            s.accept_waveform(16000, audio)
            rec.decode_stream(s)
            return s.result.text

        return transcribe

    raise ValueError(spec.backend)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--models-dir", required=True)
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--force", action="store_true", help="re-run models that already have output")
    ap.add_argument(
        "--variant", default="base", choices=["base", *sorted(set().union(*VARIANTS.values()))]
    )
    ap.add_argument("--hotwords-score", type=float, default=HOTWORDS_SCORE)
    a = ap.parse_args()
    work, models_dir = Path(a.work_dir), Path(a.models_dir)
    (work / "hyp" / "noise").mkdir(parents=True, exist_ok=True)
    (work / "runs").mkdir(exist_ok=True)
    with open(work / "manifest.jsonl", encoding="utf-8") as f:
        recs = [json.loads(line) for line in f]
    audio_s = sum(r["duration"] for r in recs)
    noise = []
    if (work / "noise.jsonl").exists():
        with open(work / "noise.jsonl", encoding="utf-8") as f:
            noise = [json.loads(line) for line in f]

    for spec in MODELS:
        if a.only and spec.name not in a.only:
            continue
        if a.variant != "base" and a.variant not in VARIANTS.get(spec.backend, ()):
            continue  # each stack has its own kind of biasing (VARIANTS)
        name = spec.name
        if a.variant != "base":
            transducer = spec.backend in ("zipformer", "sherpa-transducer")
            name += f"+{a.variant}" + (
                f"{a.hotwords_score:g}" if a.variant == "hotwords" and transducer else ""
            )
        out = work / "hyp" / f"{name}.jsonl"
        if out.exists() and not a.force:
            print(f"{name}: done, skipping")
            continue
        print(f"{name}: loading", flush=True)
        try:
            with PeakMonitor() as mon:
                t0 = time.perf_counter()
                transcribe = load(spec, models_dir, a.variant, a.hotwords_score, work)
                t_load = time.perf_counter() - t0
                transcribe(sf.read(recs[0]["segments"][0]["path"], dtype="float32")[0])  # warm-up
                rows, t_dec = [], 0.0
                for r in recs:
                    parts: list[str] = []
                    secs: list[float] = []
                    for seg in r["segments"]:
                        audio = sf.read(seg["path"], dtype="float32")[0]
                        t1 = time.perf_counter()
                        # the previous line is the model's own output, so its errors carry over
                        parts.append(transcribe(audio, parts[-1] if parts else ""))
                        secs.append(round(time.perf_counter() - t1, 4))
                        t_dec += secs[-1]
                    rows.append(
                        {"id": r["id"], "hyp": " ".join(parts), "segments": parts, "seg_s": secs}
                    )
                    print(f"  {r['id']}: {sum(secs):.1f}s, slowest {max(secs):.1f}s", flush=True)
                noise_rows = [
                    {
                        "id": n["id"],
                        "kind": n["kind"],
                        "hyp": transcribe(sf.read(n["path"], dtype="float32")[0]),
                    }
                    for n in noise
                ]
        except Exception as e:  # OOM or a broken runtime is a result too
            print(f"{name}: FAILED {type(e).__name__}: {e}")
            run = {"model": name, "status": "failed", "error": f"{type(e).__name__}: {e}"}
            (work / "runs" / f"{name}.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
            continue
        with open(out, "w", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        with open(work / "hyp" / "noise" / f"{name}.jsonl", "w", encoding="utf-8") as f:
            for row in noise_rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
        run = {
            "model": name,
            "status": "ok",
            "device": spec.device,
            "compute_type": spec.compute_type,
            "load_s": round(t_load, 1),
            "decode_s": round(t_dec, 1),
            "audio_s": round(audio_s, 1),
            "rtf": round(t_dec / audio_s, 4),
            "gpu_mb": max(0, mon.gpu_peak - mon.gpu_base),
            "ram_mb": round(mon.ram_peak / 2**20),
        }
        (work / "runs" / f"{name}.json").write_text(json.dumps(run, indent=1), encoding="utf-8")
        print(f"{name}: RTF {run['rtf']}, VRAM {run['gpu_mb']} MB, RAM {run['ram_mb']} MB")
        del transcribe
        release_gpu()


if __name__ == "__main__":
    main()
