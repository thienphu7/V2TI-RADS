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
