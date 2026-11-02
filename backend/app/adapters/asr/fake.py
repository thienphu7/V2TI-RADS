"""Deterministic ASR adapter for tests and CI."""


class FakeAsrEngine:
    """Return a fixed transcript regardless of input."""

    def __init__(self, transcript: str = "Thùy phải có một nốt đặc, giảm âm, bờ đều.") -> None:
        """Create the adapter with the transcript it will always return."""
        self._transcript = transcript

    async def transcribe(self, audio: bytes, sample_rate_hz: int) -> str:
        """Return the configured transcript."""
        return self._transcript
