"""SLM adapter for a local Ollama server (structured output via the JSON-schema `format`)."""

from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from app.core.errors import SlmModelMissingError, SlmTimeoutError, SlmUnavailableError

# keep the model in memory between dictations; the first request after start loads it
KEEP_ALIVE = "30m"


class OllamaClient:
    """Calls /api/chat the same way the SLM benchmark does (eval/slm/run_benchmark.py)."""

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Create a client with a shared connection pool."""
        self.model = model
        self._http = httpx.AsyncClient(
            base_url=base_url, timeout=httpx.Timeout(timeout_s, connect=5.0), transport=transport
        )

    async def complete_json(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: Mapping[str, Any],
        options: Mapping[str, int | float],
    ) -> str:
        """Return the model's JSON answer; thinking is off, decoding is constrained to schema."""
        body: dict[str, Any] = {
            "model": self.model,
            "messages": list(messages),
            "format": dict(schema),
            "stream": False,
            "think": False,
            "keep_alive": KEEP_ALIVE,
            "options": dict(options),
        }
        try:
            r = await self._http.post("/api/chat", json=body)
            if r.status_code == 400 and "think" in r.text:  # model without a thinking switch
                body.pop("think")
                r = await self._http.post("/api/chat", json=body)
        except httpx.TimeoutException as err:
            raise SlmTimeoutError(f"{self.model} did not answer in time") from err
        except httpx.TransportError as err:
            raise SlmUnavailableError(f"Ollama unreachable: {err}") from err
        if r.status_code == 404:
            raise SlmModelMissingError(
                f"Model {self.model} is not pulled", {"pull": f"ollama pull {self.model}"}
            )
        if r.status_code >= 400:
            # the error body can echo the request, which holds the transcript: keep the status only
            raise SlmUnavailableError(f"Ollama HTTP {r.status_code}")
        content: str = r.json()["message"]["content"]
        return content

    async def aclose(self) -> None:
        """Close the connection pool."""
        await self._http.aclose()
