"""MCP client used by the backend to reach the expense MCP server.

Each operation opens a short MCP session (connect, initialize, request, close). This keeps the
code simple and recovers by itself when the MCP server restarts. Discovered capabilities are
cached for `cache_seconds`.
"""

import json
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

import anyio
import mcp
from mcp import Client

log = logging.getLogger(__name__)

RESOURCE_SCHEME = "expense://"


class MCPClientError(Exception):
    def __init__(self, code: str, message: str, details: Any = None) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.details = details

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"code": self.code, "message": self.message}
        if self.details is not None:
            out["details"] = self.details
        return out


class MCPUnavailableError(MCPClientError):
    """The MCP server could not be reached or did not answer in time."""


class MCPToolError(MCPClientError):
    """The server answered with an error (bad arguments, not found, ...)."""


class MCPNotAllowedError(MCPClientError):
    """The backend refused the request before sending it."""


@dataclass(frozen=True)
class ToolInfo:
    name: str
    description: str
    input_schema: dict[str, Any]
    read_only: bool
    destructive: bool


@dataclass(frozen=True)
class PromptInfo:
    name: str
    description: str
    arguments: list[dict[str, Any]]


@dataclass(frozen=True)
class Capabilities:
    tools: dict[str, ToolInfo]
    resources: list[str]
    resource_templates: list[str]
    prompts: dict[str, PromptInfo]


class MCPClient:
    def __init__(
        self,
        url: str,
        *,
        allowed_tools: frozenset[str],
        timeout: float = 15.0,
        cache_seconds: float = 300.0,
    ) -> None:
        self.url = url
        self.allowed_tools = allowed_tools
        self.timeout = timeout
        self.cache_seconds = cache_seconds
        self._cache: Capabilities | None = None
        self._cached_at = 0.0

    # ---------------------------------------------------------------- discovery

    async def discover(self, refresh: bool = False) -> Capabilities:
        fresh = time.monotonic() - self._cached_at < self.cache_seconds
        if self._cache and fresh and not refresh:
            return self._cache
        self._cache = await self._run(self._fetch_capabilities)
        self._cached_at = time.monotonic()
        return self._cache

    async def list_tools(self) -> list[ToolInfo]:
        return list((await self.discover()).tools.values())

    async def _fetch_capabilities(self, client: Client) -> Capabilities:
        tools = {}
        for tool in (await client.list_tools()).tools:
            if tool.name not in self.allowed_tools:
                log.warning("Ignoring MCP tool %r: not in the allowlist", tool.name)
                continue
            hints = tool.annotations
            tools[tool.name] = ToolInfo(
                name=tool.name,
                description=tool.description or "",
                input_schema=tool.input_schema,
                read_only=bool(hints and hints.read_only_hint),
                destructive=bool(hints and hints.destructive_hint),
            )
        resources = [str(r.uri) for r in (await client.list_resources()).resources]
        templates = [
            t.uri_template for t in (await client.list_resource_templates()).resource_templates
        ]
        prompts = {
            p.name: PromptInfo(
                name=p.name,
                description=p.description or "",
                arguments=[
                    {"name": a.name, "required": bool(a.required)} for a in p.arguments or []
                ],
            )
            for p in (await client.list_prompts()).prompts
        }
        log.info(
            "MCP discovery: %d tools, %d resources, %d templates, %d prompts",
            len(tools),
            len(resources),
            len(templates),
            len(prompts),
        )
        return Capabilities(tools, resources, templates, prompts)

    # ---------------------------------------------------------------- operations

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        if name not in self.allowed_tools:
            raise MCPNotAllowedError("tool_not_allowed", f"Tool {name!r} is not allowed")

        started = time.perf_counter()
        result = await self._run(lambda client: client.call_tool(name, arguments or {}))
        elapsed_ms = round((time.perf_counter() - started) * 1000)
        log.info("MCP tool %s finished in %d ms (error=%s)", name, elapsed_ms, result.is_error)

        text = "".join(getattr(c, "text", "") for c in result.content)
        if result.is_error:
            raise _parse_tool_error(text)
        if result.structured_content is not None:
            return result.structured_content
        return json.loads(text)

    async def read_resource(self, uri: str) -> dict[str, Any]:
        if not uri.startswith(RESOURCE_SCHEME):
            raise MCPNotAllowedError("resource_not_allowed", f"Only {RESOURCE_SCHEME} URIs")
        result = await self._run(lambda client: client.read_resource(uri))
        return json.loads(result.contents[0].text)

    async def get_prompt(self, name: str, arguments: dict[str, Any] | None = None) -> str:
        args = {k: str(v) for k, v in (arguments or {}).items() if v is not None}
        result = await self._run(lambda client: client.get_prompt(name, args))
        return "\n\n".join(m.content.text for m in result.messages if m.content.type == "text")

    async def ping(self) -> bool:
        # The MCP "ping" request was removed from the spec, so a tool listing is used instead.
        try:
            await self._run(lambda client: client.list_tools())
            return True
        except MCPClientError:
            return False

    # ---------------------------------------------------------------- session handling

    async def _run(self, operation: Callable[[Client], Awaitable[Any]]) -> Any:
        try:
            with anyio.fail_after(self.timeout):
                async with Client(self.url) as client:
                    # Caught here: errors that escape the session come out wrapped in
                    # ExceptionGroups and would look like a connection failure.
                    try:
                        return await operation(client)
                    except mcp.MCPError as e:
                        protocol_error = e
        except TimeoutError:
            raise MCPUnavailableError(
                "mcp_timeout", f"MCP server did not answer within {self.timeout:g}s"
            ) from None
        except Exception as e:
            log.warning("MCP server unreachable at %s: %r", self.url, e)
            raise MCPUnavailableError(
                "mcp_unavailable", f"Cannot reach the MCP server at {self.url}"
            ) from e
        raise MCPToolError("mcp_error", str(protocol_error)) from None


def _parse_tool_error(text: str) -> MCPToolError:
    """Tool errors look like 'Error executing tool x: {"code": ..., "message": ...}'."""
    start = text.find("{")
    if start != -1:
        try:
            body = json.loads(text[start:])
            return MCPToolError(
                body.get("code", "tool_error"), body.get("message", text), body.get("details")
            )
        except ValueError:
            pass
    return MCPToolError("tool_error", text)
