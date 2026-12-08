# MCP client (backend)

`backend/app/mcp/client.py`: how the backend talks to the MCP server. The backend never opens
the spreadsheet; this client is its only way to reach expense data.

## Client vs server

| MCP client (backend) | MCP server (`mcp_server/`) |
|---|---|
| Connects, discovers, calls | Implements tools, resources, prompts |
| Decides **which** tools may be called (allowlist) | Validates **arguments** and runs the operation |
| Turns results and errors into Python values | Returns structured JSON or JSON errors |
| Never touches the spreadsheet | The only code that touches the spreadsheet |

## Usage

```python
mcp = MCPClient("http://127.0.0.1:8101/mcp", allowed_tools=settings.allowed_tools)

caps = await mcp.discover()             # tools, resources, templates, prompts (cached)
await mcp.call_tool("add_expense", {...})   # -> dict (structured result)
await mcp.read_resource("expense://statistics")   # -> dict
await mcp.get_prompt("monthly_report", {"year": 2026, "month": 12})   # -> str
await mcp.ping()                        # -> bool, used by GET /health
```

In FastAPI, the client is created once (`app.state.mcp`) and injected with
`Depends(get_mcp)`. Startup tries one discovery. If the MCP server is down, the backend still
starts and retries on first use.

## Lifecycle

Each operation opens a short session: connect, initialize, request, close. This means:
- restarting the MCP server needs no backend restart (covered by a test)
- no shared connection state between requests
- the cost is one extra handshake per call, which is negligible on localhost

Discovered capabilities are cached for `MCP_CACHE_SECONDS` (default 300). Use
`discover(refresh=True)` to force a fresh listing.

## Errors

| Exception | `code` | When |
|---|---|---|
| `MCPNotAllowedError` | `tool_not_allowed`, `resource_not_allowed` | Refused by the backend before sending (not in `MCP_TOOL_ALLOWLIST`, or not an `expense://` URI) |
| `MCPToolError` | the server's code: `invalid_argument`, `not_found`, `confirmation_required`, … | The tool ran and failed. `details` holds field errors. |
| `MCPToolError` | `tool_error` | The SDK rejected the arguments against the tool's input schema |
| `MCPToolError` | `mcp_error` | Protocol error, e.g. unknown resource or prompt |
| `MCPUnavailableError` | `mcp_unavailable`, `mcp_timeout` | Server not reachable, or no answer within `MCP_TIMEOUT_SECONDS` |

All of them have `.to_dict()` for structured API responses.

## SDK notes (MCP Python SDK 2.3)

- The `ping` request was removed in the 2026-07-28 spec, so `ping()` sends a `tools/list` instead.
- Errors raised inside `async with Client(...)` come out wrapped in `ExceptionGroup`. Protocol
  errors are therefore caught inside the session and re-raised after it closes.

## Tests

`backend/tests/test_mcp_client.py` runs against the **real MCP server process** (started from
`mcp_server/.venv` on a temporary spreadsheet). It covers discovery, the allowlist, tool calls,
parsed errors, resources, prompts, server down, timeout, restart recovery, and `/health`.
