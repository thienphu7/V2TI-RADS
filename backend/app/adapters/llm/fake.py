"""Deterministic LLM adapter for tests and CI."""


class FakeLlmClient:
    """Return a fixed JSON response regardless of input."""

    def __init__(self, response: str = "{}") -> None:
        """Create the adapter with the JSON text it will always return."""
        self._response = response

    async def extract(self, system_prompt: str, transcript: str, schema: dict[str, object]) -> str:
        """Return the configured JSON text."""
        return self._response
