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
