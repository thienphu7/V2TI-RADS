"""Deterministic ASR adapter for tests and CI."""

from collections.abc import Sequence


class FakeAsrEngine:
    """Return a fixed transcript regardless of input."""

    name = "fake"

    def __init__(self, transcript: str = "Thùy phải có một nốt đặc, giảm âm, bờ đều.") -> None:
        """Create the adapter with the transcript it will always return."""
        self._transcript = transcript
        self.loaded = False

    def load(self) -> None:
        """Pretend to load."""
        self.loaded = True

    def unload(self) -> None:
        """Pretend to unload."""
        self.loaded = False

    async def transcribe(
        self,
        audio: bytes,
        sample_rate_hz: int,
        context: str = "",
        terms: Sequence[str] | None = None,
    ) -> str:
        """Return the configured transcript."""
        return self._transcript
