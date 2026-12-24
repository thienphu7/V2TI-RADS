import json
from pathlib import Path

import httpx
import pytest

from app.adapters.slm.openai_compat import (
    OpenAICompatClient,
    adapt_body,
    answer_text,
    chat_body,
    provider_options,
)
from app.core.config import Settings
from app.core.errors import SlmModelMissingError, SlmTimeoutError, SlmUnavailableError
from app.forms.tirads import get_ontology
from app.forms.tirads.prompt import extraction_request
from app.main import build_slm
from app.services.rads.registry import RadsContext, RadsRegistry
from app.services.reports import load_rules

ANSWER = '{"nodules": []}'
SENTINEL = "Nguyễn Văn SENTINEL"


def ok(content: str = ANSWER) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def api(handler, reasoning: str = "") -> OpenAICompatClient:
    return OpenAICompatClient(
        "https://api.example/v1",
        "qwen/qwen3-32b",
        "sk-test",
        5,
        reasoning,
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.anyio
async def test_request_carries_the_benchmark_prompt_schema_and_options() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return ok()

    req = extraction_request(get_ontology())
    out = await api(handler, "none").complete_json(req.messages("x"), req.schema, req.options)
    assert out == ANSWER
    sent = seen[0]
    assert sent.url == "https://api.example/v1/chat/completions"
    assert sent.headers["authorization"] == "Bearer sk-test"
    body = json.loads(sent.content)
    assert body == chat_body("qwen/qwen3-32b", req.messages("x"), req.schema, req.options, "none")
    assert body["response_format"]["json_schema"]["schema"] == req.schema
    assert body["temperature"] == req.options["temperature"]
    assert body["max_tokens"] == req.options["num_predict"]
    assert body["reasoning_effort"] == "none"
    assert "num_ctx" not in body


@pytest.mark.anyio
async def test_gemini_gets_no_seed_which_its_openai_endpoint_refuses() -> None:
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return ok()

    req = extraction_request(get_ontology())
    gemini = OpenAICompatClient(
        "https://generativelanguage.googleapis.com/v1beta/openai",
        "gemini-3.1-flash-lite",
        "key",
        5,
        transport=httpx.MockTransport(handler),
    )
    await gemini.complete_json(req.messages("x"), req.schema, req.options)
    assert "seed" not in bodies[0]
    assert bodies[0]["temperature"] == req.options["temperature"]
    assert "seed" in req.options  # the shared options are not changed


def test_other_providers_keep_the_seed() -> None:
    options = {"temperature": 0, "seed": 0, "num_predict": 10}
    assert provider_options("https://api.groq.com/openai/v1", options) == options


@pytest.mark.anyio
async def test_schema_refused_falls_back_to_a_json_object() -> None:
    formats: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        fmt = json.loads(request.content)["response_format"]["type"]
        formats.append(fmt)
        return httpx.Response(400) if fmt == "json_schema" else ok()

    assert await api(handler).complete_json([], {}, {}) == ANSWER
    assert formats == ["json_schema", "json_object"]


def test_think_block_is_dropped() -> None:
    reply = {"choices": [{"message": {"content": "<think>\nhmm\n</think>\n" + ANSWER}}]}
    assert answer_text(reply) == ANSWER


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "error"),
    [(404, SlmModelMissingError), (401, SlmUnavailableError), (429, SlmUnavailableError)],
)
async def test_errors_are_typed(status: int, error: type[Exception]) -> None:
    with pytest.raises(error):
        await api(lambda r: httpx.Response(status)).complete_json([], {}, {})


@pytest.mark.anyio
async def test_a_short_rate_limit_is_waited_out(monkeypatch) -> None:
    waits: list[float] = []

    async def no_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr("app.adapters.slm.openai_compat.asyncio.sleep", no_sleep)
    replies = iter([httpx.Response(429, headers={"retry-after": "7"}), ok()])
    assert await api(lambda r: next(replies)).complete_json([], {}, {}) == ANSWER
    assert waits == [7.5]


@pytest.mark.anyio
@pytest.mark.parametrize("retry_after", ["3600", "", "soon"])
async def test_a_long_or_unknown_rate_limit_fails_at_once(monkeypatch, retry_after: str) -> None:
    async def no_sleep(seconds: float) -> None:
        raise AssertionError("must not wait")

    monkeypatch.setattr("app.adapters.slm.openai_compat.asyncio.sleep", no_sleep)
    reply = httpx.Response(429, headers={"retry-after": retry_after})
    with pytest.raises(SlmUnavailableError):
        await api(lambda r: reply).complete_json([], {}, {})


@pytest.mark.anyio
async def test_rate_limit_retries_are_bounded(monkeypatch) -> None:
    calls: list[int] = []

    async def no_sleep(seconds: float) -> None:
        return None

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(1)
        return httpx.Response(429, headers={"retry-after": "1"})

    monkeypatch.setattr("app.adapters.slm.openai_compat.asyncio.sleep", no_sleep)
    with pytest.raises(SlmUnavailableError):
        await api(handler).complete_json([], {}, {})
    assert len(calls) == 1 + OpenAICompatClient.RATE_LIMIT_RETRIES


@pytest.mark.anyio
async def test_an_overloaded_model_is_tried_again_shortly(monkeypatch) -> None:
    waits: list[float] = []

    async def no_sleep(seconds: float) -> None:
        waits.append(seconds)

    monkeypatch.setattr("app.adapters.slm.openai_compat.asyncio.sleep", no_sleep)
    replies = iter([httpx.Response(503), ok()])  # Gemini: "model is experiencing high demand"
    assert await api(lambda r: next(replies)).complete_json([], {}, {}) == ANSWER
    assert waits == [OpenAICompatClient.OVERLOAD_WAIT_S + 0.5]


@pytest.mark.anyio
async def test_timeouts_and_unreachable_are_typed() -> None:
    def slow(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(SlmTimeoutError):
        await api(slow).complete_json([], {}, {})
    with pytest.raises(SlmUnavailableError):
        await api(refuse).complete_json([], {}, {})


@pytest.mark.anyio
async def test_error_body_and_key_are_not_kept() -> None:
    """An error body can echo the transcript; neither it nor the key reaches the error."""
    echo = api(lambda r: httpx.Response(500, json={"error": f"bad input near {SENTINEL}"}))
    with pytest.raises(SlmUnavailableError) as caught:
        await echo.complete_json([{"role": "user", "content": SENTINEL}], {}, {})
    text = f"{caught.value.message} {caught.value.details} {caught.value}"
    assert "500" in caught.value.message
    assert SENTINEL not in text and "sk-test" not in text


def test_openai_backend_needs_a_key() -> None:
    settings = Settings(slm_backend="openai", slm_api_key="")
    with pytest.raises(ValueError, match="V2R_SLM_API_KEY"):
        build_slm(settings, service=None)  # type: ignore[arg-type]


@pytest.mark.anyio
async def test_openai_backend_is_built_from_settings() -> None:
    settings = Settings(
        slm_backend="openai",
        slm_base_url="https://api.example/v1",
        slm_model="m",
        slm_api_key="sk-test",
    )

    class Service:
        store_slm_result = None
        systems = RadsRegistry(RadsContext(Path("data/forms"), load_rules()), [])

    runner = build_slm(settings, Service())  # type: ignore[arg-type]
    assert runner is not None
    await runner.aclose()


def refused(message: str) -> httpx.Response:
    return httpx.Response(400, json={"error": {"message": message}})


@pytest.mark.parametrize(
    ("message", "removed", "added"),
    [
        (
            "Unsupported parameter: 'max_tokens' is not supported with this model. "
            "Use 'max_completion_tokens' instead.",
            "max_tokens",
            "max_completion_tokens",
        ),
        (
            "Unsupported value: 'temperature' does not support 0 with this model. "
            "Only the default (1) value is supported.",
            "temperature",
            None,
        ),
        ("Unsupported parameter: 'seed' is not supported with this model.", "seed", None),
    ],
)
def test_adapt_body_drops_or_renames_what_the_model_refuses(
    message: str, removed: str, added: str | None
) -> None:
    body = {"model": "m", "max_tokens": 3072, "temperature": 0, "seed": 0}
    out = adapt_body(body, message)
    assert out is not None
    assert removed not in out
    if added:
        assert out[added] == 3072
    assert body == {"model": "m", "max_tokens": 3072, "temperature": 0, "seed": 0}


def test_adapt_body_gives_up_on_other_errors() -> None:
    assert adapt_body({"model": "m", "temperature": 0}, "Invalid schema") is None
    # a parameter the body does not hold cannot be the cause
    assert adapt_body({"model": "m"}, "Unsupported value: 'temperature' does not support 0") is None


@pytest.mark.anyio
async def test_refused_parameters_are_adapted_and_the_schema_is_kept() -> None:
    bodies: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        bodies.append(body)
        if "max_tokens" in body:
            return refused("Unsupported parameter: 'max_tokens' is not supported with this model.")
        if "temperature" in body:
            return refused("Unsupported value: 'temperature' does not support 0 with this model.")
        return ok()

    req = extraction_request(get_ontology())
    client = api(handler)
    assert await client.complete_json(req.messages("x"), req.schema, req.options) == ANSWER
    last = bodies[-1]
    assert last["max_completion_tokens"] == req.options["num_predict"]
    assert "temperature" not in last
    assert last["response_format"]["type"] == "json_schema"
    # the next call goes straight to the adapted request
    bodies.clear()
    await client.complete_json(req.messages("y"), req.schema, req.options)
    assert len(bodies) == 1
