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
    llm_backend: str = "fake"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:7b-instruct"
    llm_timeout_s: float = 60.0
    prompt_extraction_version: str = "v1"
    rules_path: str = "data/schemas/tirads_rules.json"


@lru_cache
def get_settings() -> Settings:
    """Return the cached settings instance."""
    return Settings()
