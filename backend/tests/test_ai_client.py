"""AI API client: success and every failure mode, using httpx's mock transport."""

import json
import logging

import httpx
import pytest

from app.ai.client import AIClient, AIError

SCHEMA = {"type": "object"}
SUCCESS = {
    "output": {"intent": "general_question"},
    "model": "claude-haiku-5-5",
    "ms": 2124,
    "usage": {"input": 1334, "output": 75},
}


def ai_with(handler) -> AIClient:
    return AIClient("http://ai.test", transport=httpx.MockTransport(handler))


async def test_sends_the_exact_contract_and_parses_the_result():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json=SUCCESS)

    result = await ai_with(handler).generate("sys", "hello", SCHEMA)
    assert seen["url"] == "http://ai.test/generate"
    assert seen["body"] == {
        "system": "sys",
        "prompt": "hello",
        "schema": SCHEMA,
        "effort": "medium",
        "model": "claude-haiku-5-5",
    }
    assert result.output == {"intent": "general_question"}
    assert (result.model, result.ms, result.input_tokens, result.output_tokens) == (
        "claude-haiku-5-5",
        2124,
        1334,
        75,
    )


async def test_effort_and_model_can_be_overridden():
    def handler(request):
        body = json.loads(request.content)
        assert (body["effort"], body["model"]) == ("high", "claude-sonnet-5-5")
        return httpx.Response(200, json=SUCCESS)

    await ai_with(handler).generate("s", "p", SCHEMA, effort="high", model="claude-sonnet-5-5")


async def test_logs_model_latency_and_tokens(caplog):
    caplog.set_level(logging.INFO, logger="app.ai.client")
    await ai_with(lambda r: httpx.Response(200, json=SUCCESS)).generate("s", "p", SCHEMA)
    assert (
        "model=claude-haiku-5-5 effort=medium ms=2124 tokens_in=1334 tokens_out=75" in caplog.text
    )
    assert "hello" not in caplog.text


@pytest.mark.parametrize(
    ("status", "body", "code"),
    [
        (400, {"error": "KeyError: 'system'"}, "ai_bad_request"),
        (502, {"error": "usage limit reached"}, "ai_unavailable"),
        (500, {"error": "boom"}, "ai_http_error"),
    ],
)
async def test_http_errors(status, body, code):
    ai = ai_with(lambda r: httpx.Response(status, json=body))
    with pytest.raises(AIError) as exc:
        await ai.generate("s", "p", SCHEMA)
    assert (exc.value.code, exc.value.status_code) == (code, status)
    if status != 500:
        assert body["error"] in exc.value.message


async def test_502_with_non_json_body():
    ai = ai_with(lambda r: httpx.Response(502, text="Bad Gateway"))
    with pytest.raises(AIError) as exc:
        await ai.generate("s", "p", SCHEMA)
    assert exc.value.code == "ai_unavailable"


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"model": "x"}),
        httpx.Response(200, json={**SUCCESS, "usage": None}),
        httpx.Response(200, json={**SUCCESS, "output": "just text"}),
        httpx.Response(200, json=[1, 2]),
    ],
)
async def test_malformed_responses(response):
    with pytest.raises(AIError) as exc:
        await ai_with(lambda r: response).generate("s", "p", SCHEMA)
    assert exc.value.code == "ai_invalid_response"


async def test_connection_error():
    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    with pytest.raises(AIError) as exc:
        await ai_with(handler).generate("s", "p", SCHEMA)
    assert exc.value.code == "ai_unreachable"


async def test_timeout():
    def handler(request):
        raise httpx.ReadTimeout("slow", request=request)

    with pytest.raises(AIError) as exc:
        await ai_with(handler).generate("s", "p", SCHEMA)
    assert exc.value.code == "ai_timeout"


async def test_real_closed_port_is_unreachable():
    ai = AIClient("http://127.0.0.1:1", connect_timeout=2)
    with pytest.raises(AIError) as exc:
        await ai.generate("s", "p", SCHEMA)
    assert exc.value.code == "ai_unreachable"
    assert await ai.is_available() is False
    await ai.close()
