"""SLM adapter for an OpenAI-compatible chat API (Groq, Gemini, OpenRouter, ...).

Used where no GPU is at hand, such as the online demo: the request carries the same system
prompt, few-shot turns and JSON schema as the Ollama one, mapped to the chat-completions
fields. The SLM benchmark (eval/slm/run_benchmark.py --api) builds its requests with
``chat_body`` too, so it measures exactly what the app sends.

The transcript leaves the machine with every request: use this backend only where the consent
notice says so and only with test data.
"""

import asyncio
import re
from collections.abc import Mapping, Sequence
from typing import Any

import httpx

from app.core.errors import SlmModelMissingError, SlmTimeoutError, SlmUnavailableError

# a reasoning model may still put its thoughts before the answer
_THINK = re.compile(r"^\s*<think>.*?</think>\s*", re.DOTALL)

# options a provider's OpenAI-compatible endpoint refuses with HTTP 400, by host
_REFUSED_OPTIONS = {"generativelanguage.googleapis.com": frozenset({"seed"})}


def provider_options(base_url: str, options: Mapping[str, int | float]) -> dict[str, int | float]:
    """``options`` without those the provider at ``base_url`` refuses (Gemini: seed)."""
    refused = _REFUSED_OPTIONS.get(httpx.URL(base_url).host, frozenset())
    return {k: v for k, v in options.items() if k not in refused}


def schema_name(schema: Mapping[str, Any]) -> str:
    """Name of the answer schema: ``voice2tirads/lungrads_extraction/0.1`` -> the middle part."""
    parts = str(schema.get("$id", "")).split("/")
    return parts[1] if len(parts) == 3 and parts[1] else "tirads_extraction"


def chat_body(
    model: str,
    messages: Sequence[Mapping[str, str]],
    schema: Mapping[str, Any],
    options: Mapping[str, int | float],
    reasoning_effort: str = "",
    structured: bool = True,
) -> dict[str, Any]:
    """The chat-completions request for one extraction.

    ``options`` are the Ollama options of the benchmark: temperature, seed and num_predict map
    to their chat-completions names; num_ctx has no equivalent (the provider sets the context).
    ``structured`` asks for the JSON schema; False asks for any JSON object, for providers or
    models without schema-constrained output. Strict mode is not asked for: Groq does not
    constrain the generation of most models with it, it only refuses a non-matching answer
    with HTTP 400 (a misspelt key, about one case in five for qwen3.8-27b), and the app already
    validates and retries.
    """
    body: dict[str, Any] = {"model": model, "messages": [dict(m) for m in messages]}
    if "temperature" in options:
        body["temperature"] = options["temperature"]
    if "seed" in options:
        body["seed"] = options["seed"]
    if "num_predict" in options:
        body["max_tokens"] = options["num_predict"]
    if structured:
        body["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name(schema), "schema": dict(schema)},
        }
    else:
        body["response_format"] = {"type": "json_object"}
    if reasoning_effort:
        body["reasoning_effort"] = reasoning_effort
    return body


# a 400 naming one of these: the model refuses it (OpenAI's newer models want
# max_completion_tokens and take only the default temperature); the request is sent again without
# it, or under the new name, before falling back to unstructured JSON
_RENAMED = {"max_tokens": "max_completion_tokens"}
_DROPPABLE = ("temperature", "seed")


def adapt_body(body: Mapping[str, Any], error_message: str) -> dict[str, Any] | None:
    """``body`` changed to avoid the parameter a 400 ``error_message`` refuses, or None."""
    for key in (*_RENAMED, *_DROPPABLE):
        if key in body and f"'{key}'" in error_message:
            out = {k: v for k, v in body.items() if k != key}
            if key in _RENAMED:
                out[_RENAMED[key]] = body[key]
            return out
    return None


def _error_message(r: httpx.Response) -> str:
    try:
        return str(r.json().get("error", {}).get("message", ""))
    except ValueError:
        return ""


def answer_text(response: Mapping[str, Any]) -> str:
    """The answer of a chat-completions response, without a leading <think> block."""
    content = response["choices"][0]["message"]["content"] or ""
    return _THINK.sub("", str(content), count=1)


def _retry_after_s(response: httpx.Response) -> float | None:
    """Seconds a 429 asks to wait, when it says (free tiers limit tokens per minute)."""
    try:
        return max(0.0, float(response.headers.get("retry-after", "")))
    except ValueError:
        return None


class OpenAICompatClient:
    """Calls ``POST {base_url}/chat/completions`` with a bearer key."""

    # a 429 that asks for a short wait is waited out this many times (free tiers allow a few
    # thousand tokens a minute, about one reading); a longer wait (daily quota) fails at once
    RATE_LIMIT_RETRIES = 2
    MAX_RETRY_WAIT_S = 60.0
    # a 503 (Gemini: "model is experiencing high demand") passes in seconds: tried again after
    # this wait, within the same retries
    OVERLOAD_WAIT_S = 2.0

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str,
        timeout_s: float,
        reasoning_effort: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        """Create a client with a shared connection pool; the key never reaches a log."""
        self.model = model
        self._reasoning_effort = reasoning_effort
        self._base_url = base_url
        # parameters this model refused once (see adapt_body): every later request avoids them
        self._refused: list[str] = []
        self._http = httpx.AsyncClient(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx.Timeout(timeout_s, connect=5.0),
            transport=transport,
        )

    async def complete_json(
        self,
        messages: Sequence[Mapping[str, str]],
        schema: Mapping[str, Any],
        options: Mapping[str, int | float],
    ) -> str:
        """Return the model's JSON answer.

        Asks for the schema first; a 400 answer (schema output not supported by this model or
        provider) is retried once asking for any JSON object, and the app validates the answer
        against the schema either way.
        """
        options = provider_options(self._base_url, options)
        body = self._avoid_refused(
            chat_body(self.model, messages, schema, options, self._reasoning_effort)
        )
        try:
            r = await self._post(body)
            for _ in range(len(_RENAMED) + len(_DROPPABLE)):
                adapted = adapt_body(body, _error_message(r)) if r.status_code == 400 else None
                if adapted is None:
                    break
                self._refused = [k for k in body if k not in adapted] + self._refused
                body = adapted
                r = await self._post(body)
            if r.status_code == 400:
                body = self._avoid_refused(
                    chat_body(self.model, messages, schema, options, self._reasoning_effort, False)
                )
                r = await self._post(body)
        except httpx.TimeoutException as err:
            raise SlmTimeoutError(f"{self.model} did not answer in time") from err
        except httpx.TransportError as err:
            raise SlmUnavailableError(f"SLM API unreachable: {type(err).__name__}") from err
        # error bodies can echo the request, which holds the transcript: keep the status only
        if r.status_code == 404:
            raise SlmModelMissingError(f"Model {self.model} is not offered by the SLM API")
        if r.status_code in (401, 403):
            raise SlmUnavailableError(f"SLM API refused the key (HTTP {r.status_code})")
        if r.status_code == 429:
            raise SlmUnavailableError(
                "SLM API rate limit reached (HTTP 429)",
                {"retry_after_s": r.headers.get("retry-after")},
            )
        if r.status_code >= 400:
            raise SlmUnavailableError(f"SLM API HTTP {r.status_code}")
        try:
            return answer_text(r.json())
        except (KeyError, IndexError, TypeError, ValueError) as err:
            raise SlmUnavailableError("SLM API answered without a message") from err

    def _avoid_refused(self, body: dict[str, Any]) -> dict[str, Any]:
        for key in self._refused:
            if key in body:
                value = body.pop(key)
                if key in _RENAMED:
                    body[_RENAMED[key]] = value
        return body

    async def _post(self, body: dict[str, Any]) -> httpx.Response:
        r = await self._http.post("/chat/completions", json=body)
        for _ in range(self.RATE_LIMIT_RETRIES):
            wait = None
            if r.status_code == 429:
                wait = _retry_after_s(r)
            elif r.status_code == 503:
                wait = _retry_after_s(r) or self.OVERLOAD_WAIT_S
            if wait is None or wait > self.MAX_RETRY_WAIT_S:
                break
            await asyncio.sleep(wait + 0.5)
            r = await self._http.post("/chat/completions", json=body)
        return r

    async def aclose(self) -> None:
        """Close the connection pool."""
        await self._http.aclose()
