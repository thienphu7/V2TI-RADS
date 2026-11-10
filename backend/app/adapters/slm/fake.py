"""Deterministic SLM adapter for tests and CI (no server, no GPU)."""

from collections.abc import Mapping, Sequence
from typing import Any


class FakeSlmClient:
    """Return fixed JSON text (or raise a fixed error) and record what was asked."""

    def __init__(
        self, response: str = "{}", error: Exception | None = None, model: str = "fake"
    ) -> None:
        """Create the adapter with the JSON text it returns, or the error it raises."""
        self.model = model
        self.response = response
        self.error = error
        self.calls: list[list[Mapping[str, str]]] = []

    async def complete_json(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: Mapping[str, Any],
        options: Mapping[str, int | float],
    ) -> str:
        """Return the configured JSON text."""
        self.calls.append(list(messages))
        if self.error is not None:
            raise self.error
        return self.response

    async def aclose(self) -> None:
        """Nothing to release."""
