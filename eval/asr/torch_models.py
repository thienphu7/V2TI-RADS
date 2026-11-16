# ruff: noqa: RUF001  -- the MOSS instructions are Chinese text with full-width punctuation
"""Loaders for the round-2 PyTorch models (ChunkFormer, Qwen3-ASR, MOSS-Transcribe-Diarize).

They need the CUDA torch venv (<bench>/.venv-torch, see README), not the faster-whisper venv:
torch's CUDA wheels would pull a newer nvidia-cublas than CTranslate2 accepts. run.py imports
this module only for these backends.

Each loader returns transcribe(audio: float32 16 kHz array, prev: str) -> str, like run.load.
Decoding is greedy for all three (their reference setups); no language model.
"""

import re
from pathlib import Path

import numpy as np
import torch
from biasing import GLOSSARY_PROMPT, HOTWORDS
from models import ModelSpec

# MOSS instructions, from the model's prompt recipes (OpenMOSS/MOSS-Transcribe-Diarize,
# examples/prompts.md). The default asks for timestamps + speaker labels; "plain" asks for
# speaker labels only, so the two rows show what timestamps/diarization add to the latency.
MOSS_PROMPT = (
    "请将音频转写为文本，每一段需以起始时间戳和说话人编号（[S01]、[S02]、[S03]…）开头，"
    "正文为对应的语音内容，并在段末标注结束时间戳，以清晰标明该段语音范围。"
)
MOSS_PLAIN_PROMPT = "转录为文本，使用 [S01] [S02] [S03]等说话人标签。"
MOSS_HOTWORDS = "热词提示："  # "hotword hint:", appended to the default prompt
_TAG = re.compile(r"\[[^\]]*\]")  # [0.20] [S01] [5.48]


def moss_text(raw: str) -> str:
    """Drop timestamps and speaker labels: the dictation has one speaker."""
    return " ".join(_TAG.sub(" ", raw).split())


def load_torch_model(spec: ModelSpec, path: Path, variant: str = "base"):
    device = torch.device("cuda" if spec.device == "cuda" and torch.cuda.is_available() else "cpu")
    dtype = {"float16": torch.float16, "bfloat16": torch.bfloat16, "float32": torch.float32}[
        spec.compute_type
    ]

    if spec.backend == "chunkformer":
        from chunkformer import ChunkFormerModel

        model = ChunkFormerModel.from_pretrained(str(path)).to(device).eval()

        def features(audio, *_):
            # the package reads a file through pydub (int16 scale); feed the array directly
            import torchaudio.compliance.kaldi as kaldi

            wav = torch.as_tensor(audio * 32768.0, dtype=torch.float32, device=device)[None]
            x = kaldi.fbank(
                wav, num_mel_bins=80, frame_length=25, frame_shift=10, dither=0.0,
                energy_floor=0.0, sample_frequency=16000,
            )  # fmt: skip
            return x, x.shape[0]

        model._load_audio_and_extract_features = features

        def transcribe(audio, prev=""):
            return model.endless_decode(audio, return_timestamps=False)

        return transcribe

    if spec.backend == "qwen3-asr":
        from transformers import AutoProcessor, Qwen3ASRForConditionalGeneration

        processor = AutoProcessor.from_pretrained(str(path))
        model = Qwen3ASRForConditionalGeneration.from_pretrained(str(path), dtype=dtype)
        model = model.to(device).eval()
        prompt = GLOSSARY_PROMPT if variant == "glossary" else None

        @torch.inference_mode()
        def transcribe(audio, prev=""):
            inputs = processor.apply_transcription_request(
                audio=np.asarray(audio, dtype=np.float32), language="vi", prompt=prompt
            ).to(device, dtype)
            out = model.generate(**inputs, max_new_tokens=448, do_sample=False)
            new = out[:, inputs["input_ids"].shape[1] :]
            return processor.decode(new[0], return_format="transcription_only")

        return transcribe

    if spec.backend == "moss":
        from transformers import AutoModelForCausalLM, AutoProcessor

        # remote code shipped with the pinned checkpoint (read before use: torch/transformers only)
        model = AutoModelForCausalLM.from_pretrained(
            str(path), trust_remote_code=True, dtype=dtype, attn_implementation="sdpa"
        )
        model = model.to(device).eval()
        processor = AutoProcessor.from_pretrained(str(path), trust_remote_code=True)
        instruction = {
            "base": MOSS_PROMPT,
            "plain": MOSS_PLAIN_PROMPT,
            "hotwords": MOSS_PROMPT + MOSS_HOTWORDS + ", ".join(HOTWORDS),
        }[variant]
        messages = [
            {
                "role": "user",
                "content": [{"type": "audio", "audio": "x"}, {"type": "text", "text": instruction}],
            }
        ]
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        gen = model.generation_config
        gen.do_sample = False
        gen.max_new_tokens = 448

        @torch.inference_mode()
        def transcribe(audio, prev=""):
            kw = {"device": str(device)} if device.type == "cuda" else {}
            inputs = processor(
                text=text, audio=[np.asarray(audio, dtype=np.float32)], audio_kwargs=kw,
                return_tensors="pt",
            ).to(device)  # fmt: skip
            inputs["input_features"] = inputs["input_features"].to(dtype)
            n = int(inputs["attention_mask"][0].sum())
            with torch.autocast(device.type, dtype=dtype, enabled=device.type == "cuda"):
                out = model.generate(
                    input_ids=inputs["input_ids"],
                    attention_mask=inputs["attention_mask"],
                    input_features=inputs["input_features"],
                    audio_feature_lengths=inputs["audio_feature_lengths"],
                    audio_chunk_mapping=inputs["audio_chunk_mapping"],
                    generation_config=gen,
                )
            return moss_text(processor.tokenizer.decode(out[0][n:], skip_special_tokens=True))

        return transcribe

    raise ValueError(spec.backend)
