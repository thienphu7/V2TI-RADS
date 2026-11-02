"""Interfaces implemented by adapters."""

from typing import Protocol


class AsrEngine(Protocol):
    """Speech-to-text engine."""

    async def transcribe(self, audio: bytes, sample_rate_hz: int) -> str:
        """Return the transcript of the given audio."""
        ...


class LlmClient(Protocol):
    """Structured-output LLM client."""

    async def extract(self, system_prompt: str, transcript: str, schema: dict[str, object]) -> str:
        """Return raw JSON text conforming to the given schema."""
        ...
