"""Application settings loaded from environment variables (prefix V2T_)."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of runtime configuration."""

    model_config = SettingsConfigDict(env_prefix="V2T_", env_file=".env", extra="ignore")

    app_version: str = "0.1.0"
    env: str = "dev"
    log_level: str = "INFO"
    asr_engine: str = "fake"
    asr_model: str = "vinai/PhoWhisper-medium"
    max_audio_seconds: int = 300
    # SLM that fills findings from the transcript: "ollama" or "off" ("fake" also means off).
    # The model is the only thing to change once the benchmark picks one (eval/llm).
    llm_backend: str = "off"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen3:1.7b"
    llm_timeout_s: float = 180.0
    # wait this long after the last transcript change before asking the SLM
    llm_debounce_s: float = 1.5
    prompt_extraction_version: str = "v2"
    # ACR TI-RADS knowledge (points, vocabulary, constraints); see docs/ontology.md
    ontology_path: str = "data/ontology/tirads.yaml"
    # Department FNA rules stricter than ACR (ontology scoring.fna_always, ADR 0005).
    # off = pure ACR TI-RADS 2017, e.g. for another department or while they are reviewed.
    department_rules: bool = True
    templates_dir: str = "data/templates"
    db_path: str = "data/local/voice2tirads.sqlite3"
    seed_demo: bool = True
    ui_dir: str = "ui/dist"
    # Local ASR engines; empty paths mean the engine is reported as not installed.
    asr_default_engine: str = "fast"
    asr_preload: bool = True
    # keep both engines in memory so switching modes is instant
    asr_keep_loaded: bool = True
    asr_zipformer_dir: str = ""
    asr_zipformer_threads: int = 4
    asr_phowhisper_dir: str = ""
    asr_phowhisper_device: str = "cuda"
    asr_phowhisper_compute_type: str = "int8_float16"
    # TI-RADS vocabulary biasing (adapters/asr/biasing.py): Zipformer hotwords, PhoWhisper
    # glossary + previous-line prompt. Off = the engines as benchmarked without it.
    asr_biasing: bool = True
    # Dictation VAD (eval/results/2026-11-08-vad-segmentation.md): "silero" (speech model,
    # falls back to "energy" without faster-whisper) or "energy" (loudness above the noise).
    asr_vad: str = "silero"
    # pause that ends an utterance with Silero; shorter values split report lines
    asr_silero_end_silence_ms: int = 1000
    # energy VAD only: Silero speech check before decoding; utterances with less speech than
    # this are dropped (the engines invent text for breaths and noise). 0 turns it off.
    asr_min_speech_ms: int = 250


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
