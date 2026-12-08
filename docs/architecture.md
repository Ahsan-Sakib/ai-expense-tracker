# Architecture

## Components and boundaries

```text
┌───────────────────────┐   REST / JSON (HTTPS in release)   ┌─────────────────────────────┐
│ Android app           │ ─────────────────────────────────▶ │ FastAPI backend  :8100      │
│ Kotlin · Compose      │                                    │  conversation context       │
│ MVVM · Hilt · Retrofit│ ◀───────────────────────────────── │  intent validation          │
└───────────────────────┘     structured chat responses      │  confirmation workflow      │
                                                             │  tool allowlist             │
                                                             └──────┬───────────────┬──────┘
                                       POST /generate (HTTPX)       │               │  MCP Client
                                                                    ▼               ▼  Streamable HTTP
                                                 ┌──────────────────────┐   ┌──────────────────────────┐
                                                 │ AI API (Claude Code  │   │ Expense MCP server :8101 │
                                                 │ bridge) :8791        │   │ MCPServer (ex-FastMCP)   │
                                                 │ structured JSON out  │   │ tools·resources·prompts  │
                                                 └──────────────────────┘   └────────────┬─────────────┘
                                                                                         │ openpyxl + file lock
                                                                                         ▼
                                                                               data/expenses.xlsx
```

| Rule | Enforced by |
|---|---|
| The backend calls only allowlisted MCP tools and only reads `expense://` resources. | `MCPClient` (`MCP_TOOL_ALLOWLIST`) |
| Only the MCP server reads or writes the spreadsheet. | `backend/requirements.txt` has no spreadsheet library; `backend/tests/test_setup.py` fails if backend code imports `openpyxl` or the MCP server package. |
| The AI never executes tools. It returns a structured intent; the backend validates it with Pydantic and decides. | `parse_intent` checks the shape and the arguments against the MCP tool schemas and `ChatService` decides what runs. |
| Destructive operations (update, delete) need an explicit confirmation round trip. | `ChatService` always returns `pending_confirmation` for them; `POST /chat/confirm` (single use, expiring, scoped to the conversation) runs them; `delete_expense` also requires `confirm=true` on the MCP server. |
| Android never talks to the AI API or the MCP server. | Android only knows `API_BASE_URL`. |

## Ports and addresses (development)

| Service | Address | Setting |
|---|---|---|
| FastAPI backend | `127.0.0.1:8100` | `make run-backend` |
| MCP server | `http://127.0.0.1:8101/mcp` | `MCP_HOST`, `MCP_PORT`, `MCP_PATH` (mcp_server/.env); `MCP_SERVER_URL` (backend/.env) |
| AI API bridge | `http://127.0.0.1:8791` | `AI_API_BASE_URL` (backend/.env) |
| Android → backend | `http://127.0.0.1:8100/` via `adb reverse tcp:8100 tcp:8100` | `API_BASE_URL` in `android/local.properties` |

Ports 8000/8001 were avoided because another local project uses them.

## Key decisions

- **MCP SDK 2.x.** The official Python SDK renamed `FastMCP` to `MCPServer`
  (`from mcp.server.mcpserver import MCPServer`) in version 2. The decorator API
  (`@server.tool`, `@server.resource`, `@server.prompt`) is the same idea, so we use the
  current SDK instead of pinning the legacy 1.x line.
- **Streamable HTTP transport** between backend and MCP server. The MCP server is its own
  process with its own lifecycle and file lock, and it can be inspected with any MCP client.
  It binds to loopback only because it has no authentication.
- **Short-lived MCP sessions:** the backend opens one session per operation and caches
  discovery, so it recovers automatically when the MCP server restarts. See [mcp-client.md](mcp-client.md).
- **Separate virtual environments** for `backend/` and `mcp_server/`, so the backend cannot
  accidentally import spreadsheet code.
- **Suggested tree adjusted:** `backend/app/mcp/` contains only the MCP *client*. The server
  lives in `mcp_server/expense_mcp/` (an importable package so tests can drive it), with one
  flat file each for tools, resources and prompts instead of near-empty folders.
- **AI API discovered, not assumed.** The `/generate` contract is served by the local Claude
  Code bridge (`fir-claude-bridge/bridge.py`), verified with `GET /health` on `127.0.0.1:8791`.
  Its own timeout is 15 minutes; the backend uses a much shorter, configurable timeout.
- **Android toolchain:** AGP 9.5.3 (built-in Kotlin), Kotlin 2.5.0, Gradle 9.9.3, KSP 2.3.7,
  Hilt 2.61. Hilt 2.61 ships with `kotlin-metadata-jvm` 2.3.x, which cannot read Kotlin 2.5
  metadata, so `app/build.gradle.kts` aligns that one library with the Kotlin version.
- **Spreadsheet safety:** inter-process file lock, atomic save, backups before update/delete,
  in-place row edits, and IDs that are never reused. Details in [spreadsheet.md](spreadsheet.md).
- **Privacy:** the spreadsheet, its lock and backups are git-ignored; the Android app excludes
  all data from cloud backup and device transfer; release builds require an HTTPS backend.
