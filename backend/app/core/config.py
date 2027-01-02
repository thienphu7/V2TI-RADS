"""Application settings from environment variables (prefix V2R_; old V2T_ names still read)."""

import os
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Single source of runtime configuration."""

    model_config = SettingsConfigDict(env_prefix="V2R_", env_file=".env", extra="ignore")

    app_version: str = "0.1.0"
    env: str = "dev"
    log_level: str = "INFO"
    asr_engine: str = "fake"
    asr_model: str = "vinai/PhoWhisper-medium"
    max_audio_seconds: int = 300
    # longest enrollment reading accepted (the full script is about 60 s)
    enrollment_max_audio_seconds: int = 120
    # SLM that fills findings from the transcript: "ollama", "openai" (an OpenAI-compatible
    # chat API such as Groq or Gemini, for machines without a GPU; the transcript leaves the
    # machine) or "off" ("fake" also means off).
    # The model is the only thing to change once the benchmark picks one (eval/slm).
    slm_backend: str = "off"
    slm_base_url: str = "http://localhost:11434"
    slm_model: str = "qwen3.5:4b"
    slm_timeout_s: float = 180.0
    # "openai" backend only: the API key (never logged) and, for reasoning models, the
    # reasoning_effort to send ("none" turns thinking off; empty = not sent)
    slm_api_key: str = ""
    slm_reasoning_effort: str = ""
    # the SLM reads a dictation once, when its session ends; a transcript change made outside
    # dictation is read this long after the last such change
    slm_debounce_s: float = 1.5
    # reports the SLM reads at the same time; 0 = by backend: 4 for "openai", 1 for "ollama",
    # which has one GPU
    slm_max_parallel: int = Field(default=0, ge=0)
    # ADR 0011: the SLM answer alone fills the draft; rules only while it is off or failed
    slm_sole_source: bool = True
    prompt_extraction_version: str = "v2"
    # ACR TI-RADS knowledge (points, vocabulary, constraints); see docs/ontology.md
    ontology_path: str = "data/forms/tirads-acr-2017/ontology.yaml"
    # Department FNA rules stricter than ACR (ontology scoring.fna_always, ADR 0005).
    # off = pure ACR TI-RADS 2017, e.g. for another department or while they are reviewed.
    department_rules: bool = True
    # the printed report header (report_header.json); TI-RADS templates put here replace those of
    # the form pack
    templates_dir: str = "data/templates"
    # Form packs (data/forms/<form_id>/pack.yaml): the RADS systems offered, comma-separated,
    # the first being the default for a new report
    forms_dir: str = "data/forms"
    forms: str = "tirads-acr-2017"
    # SQLAlchemy URL of the PostgreSQL database (ADR 0006), e.g.
    # postgresql+psycopg://user:password@127.0.0.1:5432/voice2rads. Docker Compose sets it to
    # the postgres service; production points it at a managed or dedicated server.
    database_url: str = ""
    seed_demo: bool = True
    # Where patient records come from (ADR 0008): "local" = this app's database, the only
    # source until the hospital system (HIS) is connected through a new adapter.
    patient_source: str = "local"
    # local source only: allow adding patients from the new-case dialog (off in production)
    patient_registration: bool = True
    ui_dir: str = "ui/dist"
    # Local ASR engines; empty paths mean the engine is reported as not installed.
    asr_default_engine: str = "fast"
    # dictation modes offered in the UI, comma-separated: "fast,accurate", or "fast" alone where
    # there is no ElevenLabs key: the other mode is then not shown at all
    asr_modes: str = "fast,accurate"
    asr_preload: bool = True
    # keep both engines in memory so switching modes is instant
    asr_keep_loaded: bool = True
    # "accurate" mode (ADR 0011): ElevenLabs speech-to-text over its API; the audio of a dictation
    # pass leaves the machine at stop. The key is never logged. Empty key = mode not installed.
    asr_cloud_api_key: str = ""
    asr_cloud_model: str = "scribe_v2_medical"
    asr_cloud_timeout_s: float = 120.0
    asr_zipformer_dir: str = ""
    asr_zipformer_threads: int = 4
    # Vocabulary biasing (adapters/asr/biasing.py): Zipformer hotwords of the form, PhoWhisper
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
    # A dictation whose connection dropped waits this long for its browser; then what was sent
    # is decoded and stored as if the physician had ended it (services/dictation_live.py)
    dictation_resume_s: float = Field(default=30.0, ge=0)
    # Voice commands (domain/common/commands.py): what follows the wake word in a dictated
    # line is a command, not report content. Off = every line is content, as before.
    voice_commands: bool = True
    # empty = the built-in "trợ lý ơi" (commands.DEFAULT_WAKE_WORD); the match ignores tone
    # marks, case and spacing
    voice_wake_word: str = ""
    # after the wake word alone, a command is accepted if it starts within this pause
    voice_command_window_s: float = 5.0
    # trial run: commands are recognised and logged, but every line still goes to the report
    voice_commands_shadow: bool = False
    # Sign-in (ADR 0009). Off only for tests and scripts that call the API without a browser.
    auth_required: bool = True
    auth_session_hours: int = 12
    # send the session cookie over HTTPS only; turn on wherever the app is served over TLS
    auth_cookie_secure: bool = False
    # Department registration code a new account must give. Empty = sign-up is open when
    # V2R_ENV=dev and closed everywhere else.
    signup_code: str = ""
    # scrypt work factor N (a power of two); tests lower it
    auth_scrypt_n: int = 2**15
    # Legal entity named as data controller in the consent notice; empty = the default in
    # messages/consent.py. Legal must confirm the name before production.
    data_controller: str = ""
    # Consent notice text (messages/consent.py): "hospital", or "cloud_demo" for the online demo,
    # whose data sits on cloud servers and whose transcripts go to the SLM API
    consent_notice: str = "hospital"
    # Online demo (deploy/cloudrun): a banner asks for fictional data only, and the printed report
    # carries a neutral header (templates_dir/report_header.demo.json) and a watermark
    demo_mode: bool = False
    # page where demo testers leave feedback (e.g. a Google Form); empty hides the button
    feedback_url: str = ""

    @property
    def slm_parallel_limit(self) -> int:
        """Reports the SLM reads at the same time: as configured, or by backend when 0."""
        return self.slm_max_parallel or (4 if self.slm_backend == "openai" else 1)


# the prefix before the project became Voice2RADS (2026-12-09); still read, with a warning
LEGACY_PREFIX = "V2T_"
PREFIX = "V2R_"


def _env_file_values(env_file: Path) -> dict[str, str]:
    if not env_file.is_file():
        return {}
    out = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip().strip('"').strip("'")
    return out


def legacy_slm_keys(env: Mapping[str, str], env_file: Path = Path(".env")) -> list[str]:
    """*_LLM_* keys left from before the rename to V2R_SLM_*; settings ignore them."""
    keys = set(env) | set(_env_file_values(env_file))
    return sorted(
        k for k in keys if k.upper().startswith((f"{PREFIX}LLM_", f"{LEGACY_PREFIX}LLM_"))
    )


def legacy_prefix_values(env: Mapping[str, str], env_file: Path = Path(".env")) -> dict[str, str]:
    """Settings still named V2T_* (environment, then .env), by field name.

    A V2R_* name set anywhere wins over its V2T_* twin, so a half-renamed .env keeps the new
    values.
    """
    file_values = _env_file_values(env_file)
    new_names = {k.upper() for k in (*env, *file_values) if k.upper().startswith(PREFIX)}
    out: dict[str, str] = {}
    for source in (file_values, env):  # the environment overrides the .env file
        for key, value in source.items():
            name = key.upper()
            if (
                name.startswith(LEGACY_PREFIX)
                and PREFIX + name[len(LEGACY_PREFIX) :] not in new_names
            ):
                out[name[len(LEGACY_PREFIX) :].lower()] = value
    return out


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance (V2T_* names still count; see main.py's warning)."""
    legacy = {
        k: v for k, v in legacy_prefix_values(os.environ).items() if k in Settings.model_fields
    }
    return Settings(**legacy)  # type: ignore[arg-type]
