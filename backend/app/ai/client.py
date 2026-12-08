"""Client for the existing AI API: POST {AI_API_BASE_URL}/generate."""

import logging
from dataclasses import dataclass
from typing import Any

import httpx

log = logging.getLogger(__name__)


class AIError(Exception):
    def __init__(self, code: str, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class AIResult:
    output: dict[str, Any]
    model: str
    ms: int
    input_tokens: int
    output_tokens: int


class AIClient:
    def __init__(
        self,
        base_url: str,
        *,
        model: str = "claude-haiku-5-5",
        effort: str = "medium",
        timeout: float = 120.0,
        connect_timeout: float = 5.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.model = model
        self.effort = effort
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"),
            timeout=httpx.Timeout(timeout, connect=connect_timeout),
            transport=transport,
        )

    async def close(self) -> None:
        await self._http.aclose()

    async def generate(
        self,
        system: str,
        prompt: str,
        schema: dict[str, Any],
        *,
        effort: str | None = None,
        model: str | None = None,
    ) -> AIResult:
        body = {
            "system": system,
            "prompt": prompt,
            "schema": schema,
            "effort": effort or self.effort,
            "model": model or self.model,
        }
        try:
            response = await self._http.post("/generate", json=body)
        except httpx.TimeoutException:
            raise AIError("ai_timeout", "The AI service took too long to answer") from None
        except httpx.HTTPError as e:
            log.warning("AI API unreachable: %r", e)
            raise AIError("ai_unreachable", "The AI service is not reachable") from None

        if response.status_code != 200:
            raise _http_error(response)

        try:
            data = response.json()
            result = AIResult(
                output=data["output"],
                model=data["model"],
                ms=int(data["ms"]),
                input_tokens=int(data["usage"]["input"]),
                output_tokens=int(data["usage"]["output"]),
            )
        except (ValueError, KeyError, TypeError):
            log.warning("AI API returned a malformed body: %.200s", response.text)
            raise AIError("ai_invalid_response", "The AI service returned malformed data") from None
        if not isinstance(result.output, dict):
            raise AIError("ai_invalid_response", "The AI service did not return a JSON object")

        log.info(
            "AI call model=%s effort=%s ms=%d tokens_in=%d tokens_out=%d",
            result.model,
            body["effort"],
            result.ms,
            result.input_tokens,
            result.output_tokens,
        )
        return result

    async def is_available(self) -> bool:
        try:
            response = await self._http.get("/health", timeout=5)
            return response.status_code == 200
        except httpx.HTTPError:
            return False


def _http_error(response: httpx.Response) -> AIError:
    try:
        detail = response.json().get("error", "")
    except ValueError:
        detail = response.text[:200]
    log.warning("AI API HTTP %d: %s", response.status_code, detail)

    if response.status_code == 400:
        return AIError("ai_bad_request", f"The AI service rejected the request: {detail}", 400)
    if response.status_code == 502:
        # Claude Code failed: not signed in, usage limit reached, or timed out.
        return AIError("ai_unavailable", f"The AI service failed: {detail}", 502)
    return AIError(
        "ai_http_error",
        f"The AI service answered HTTP {response.status_code}",
        response.status_code,
    )
