# ASR benchmark

Compares local Vietnamese ASR models on recordings of the synthetic dictation scripts
(`synthetic_all.jsonl`, column `input`). Models are listed in `models.py`.

Heavy dependencies (CUDA wheels, torch for conversion) live in a separate venv, not in
the project `pyproject.toml`:

```bash
uv venv --python 3.11 <bench>/.venv
uv pip install --python <bench>/.venv faster-whisper sherpa-onnx nvidia-cublas-cu12 "nvidia-cudnn-cu12==9.*" transformers sentencepiece soundfile numpy jiwer psutil
uv pip install --python <bench>/.venv torch --index-url https://download.pytorch.org/whl/cpu
```

Run (set `HF_HOME` to a disk with ~20 GB free and `PYTHONIOENCODING=utf-8` on Windows):

```bash
python eval/asr/convert.py --models-dir <bench>/models          # PhoWhisper, MultiMed -> CTranslate2
python eval/asr/prepare.py --audio-dir <audio> --data <synthetic_all.jsonl> --work-dir <bench>/work
python eval/asr/run.py --work-dir <bench>/work --models-dir <bench>/models
python eval/asr/score.py --work-dir <bench>/work --out eval/results/asr
```

Notes:

- `prepare.py` cuts each recording once with Silero VAD into segments of at most 20 s;
  every model decodes the same segments.
- References are the reading scripts, not verbatim transcripts: misreads, repeats and
  restarts by the readers count as model errors for every model alike.
- `textnorm.normalize` maps digits, "KT", "T4", "1/3", Roman numerals and TI-RADS
  spellings to one spoken form and drops fillers before scoring.

## Round 2 (2026-11-15): new candidates

Results: `eval/results/2026-11-15-asr-benchmark-round2.md`. Round-2 entries in `models.py`
have `round=2`; `download.py` fetches them into `<bench>/models/<name>` at a pinned revision
(a `REVISION` file in each folder). Extra backends: `sherpa-transducer` (any local sherpa-onnx
transducer), `onnx-asr` (Parakeet CTC), and `torch_models.py` (ChunkFormer, Qwen3-ASR, MOSS).

The PyTorch models need a second venv: CUDA torch wheels pull an `nvidia-cublas` newer than
CTranslate2 accepts, and MOSS needs transformers 5.22 (the `qwen-asr` package pins 4.57, so
Qwen3-ASR runs through the Transformers-native `-hf` checkpoint instead).

```bash
uv pip install --python <bench>/.venv onnx-asr
uv venv --python 3.11 <bench>/.venv-torch
uv pip install --python <bench>/.venv-torch torch torchaudio --index-url https://download.pytorch.org/whl/cu126
uv pip install --python <bench>/.venv-torch "transformers==5.22.1" accelerate librosa soundfile psutil jiwer numpy huggingface_hub pyyaml pandas tqdm colorama pydub sentencepiece
uv pip install --python <bench>/.venv-torch --no-deps chunkformer   # its deps include deepspeed, which does not build on Windows

<bench>/.venv/Scripts/python eval/asr/download.py --models-dir <bench>/models
<bench>/.venv/Scripts/python eval/asr/convert.py --models-dir <bench>/models --only phoasr-whisper-small
```

Run each cut (`work-r2` = round-1 20 s cuts, `work-app-r2` = the app's ≤ 12 s cuts; copy
`manifest.jsonl` and `noise.jsonl` from `work` / `work-app`) with the venv each model needs
(`venv="torch"` in `models.py`), then the biasing variants on the app cuts. Set
`TQDM_DISABLE=1` (ChunkFormer prints a progress bar per utterance):

```bash
<bench>/.venv/Scripts/python eval/asr/run.py --work-dir <bench>/work-app-r2 --models-dir <bench>/models \
    --only phowhisper-large zipformer-30m-rnnt vietasr-zipformer-68m gipformer1.5-68m ...
<bench>/.venv-torch/Scripts/python eval/asr/run.py --work-dir <bench>/work-app-r2 --models-dir <bench>/models \
    --only chunkformer-rnnt-large qwen3-asr-0.6b moss-vi-6000h moss-base
<bench>/.venv/Scripts/python eval/asr/run.py ... --variant hotwords --hotwords-score 1.5   # transducers
<bench>/.venv/Scripts/python eval/asr/run.py ... --variant glossary_prev                  # Whisper family
<bench>/.venv-torch/Scripts/python eval/asr/run.py ... --variant glossary                 # Qwen3-ASR context
<bench>/.venv-torch/Scripts/python eval/asr/run.py ... --variant hotwords|plain           # MOSS
<bench>/.venv/Scripts/python eval/asr/score.py --work-dir <bench>/work-app-r2 --out eval/results/asr-round2-app
uv run --all-extras python eval/asr/downstream.py --work-dir <bench>/work-app-r2 --out eval/results/asr-round2-app
```

`run.py` now also stores per-utterance decode seconds (`seg_s`), which `score.py` turns into
p50/p95 latency per utterance and mean seconds per recording. `downstream.py` runs the app's
rule-based extraction on each model's utterances and scores the report fields against the
gold of the SLM benchmark (`eval/slm/data/cases.jsonl`).

### Later single-model checks

Entries with `round=3` in `models.py` were checked one at a time against the engines in use,
on the same round-2 cuts. `sherpa-transducer` sources may be a subfolder (`<model>/offline/fp32`);
`bpe.model` is then taken from the nearest parent folder, and the hotword list is written in
the case of the model's `tokens.txt`.

- VietNote-Zipformer-78M (`eval/results/2026-12-02-asr-vietnote.md`): worse than both engines;
  CC BY-NC-SA 4.0.

## Biasing experiment (prompt / hotwords)

`biasing.py` holds a Whisper `initial_prompt` glossary and a Zipformer hotword list.
`segment_app.py` re-cuts the recordings with the app's own VAD (and writes no-speech clips to
`noise.jsonl`), so the variants are also measured on the pieces the app decodes:

```bash
<bench>/.venv/Scripts/python eval/asr/segment_app.py decode --audio-dir <audio> --out <bench>/raw16k
uv run python eval/asr/segment_app.py cut --raw-dir <bench>/raw16k \
    --manifest <bench>/work/manifest.jsonl --out <bench>/work-app
python eval/asr/run.py --work-dir <bench>/work-app --models-dir <bench>/models \
    --only phowhisper-large --variant glossary_prev
python eval/asr/run.py --work-dir <bench>/work-app --models-dir <bench>/models \
    --only zipformer-30m-rnnt --variant hotwords --hotwords-score 1.5
python eval/asr/score.py --work-dir <bench>/work-app --out eval/results/asr-app
```

Results: `eval/results/2026-11-08-asr-biasing.md`.

## VAD experiment (energy / Silero)

`segment_app.py cut` takes `--detector energy|silero`, `--gate` (Silero speech check),
`--noise none|pink|bursts` and `--end-silence-ms`. Each cut goes to its own folder under
`<bench>/seg/`; decode each folder with `run.py --only zipformer-30m-rnnt`, then:

```bash
python eval/asr/seg_score.py --raw-dir <bench>/raw16k --seg-dir <bench>/seg
```

Results: `eval/results/2026-11-08-vad-segmentation.md`.
