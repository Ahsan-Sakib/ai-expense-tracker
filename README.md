# AI Expense Tracker

Manage personal expenses by chatting in an Android app ("Add 500 taka for lunch today",
"How much did I spend on food last week?"). Expenses live in a local Excel file on this Mac,
reachable **only** through an MCP server.

```text
Android (Compose) ──REST──▶ FastAPI backend ──▶ AI API (POST /generate, structured intent)
                                   │
                                   └── MCP Client ──▶ MCP server ──▶ data/expenses.xlsx
```

See [docs/architecture.md](docs/architecture.md) for boundaries, ports and design decisions,
[docs/spreadsheet.md](docs/spreadsheet.md) for the file format, and
[docs/mcp-server.md](docs/mcp-server.md) for the MCP tools, resources and prompts, and
[docs/mcp-client.md](docs/mcp-client.md) for how the backend calls them, and
[docs/ai-integration.md](docs/ai-integration.md) for the AI API and intent validation, and
[docs/chat-api.md](docs/chat-api.md) for the REST API used by the Android app, and
[docs/android.md](docs/android.md) for the app's screens, structure and tests.

## Repository layout

```text
android/          Kotlin + Jetpack Compose app (MVVM, Hilt, Retrofit, StateFlow)
backend/          FastAPI backend: chat orchestration, AI client, MCP *client*
  app/api/        HTTP routers
  app/ai/         Client for the existing /generate API + structured schemas
  app/mcp/        MCP client (never the server)
  app/services/   Conversation context, intent handling, confirmations
  app/schemas/    Request/response models
mcp_server/       MCP server (the only code that touches the spreadsheet)
  expense_mcp/    server.py, tools.py, resources.py, prompts.py, spreadsheet/
data/             Runtime spreadsheet location (git-ignored except README)
docs/             Architecture and milestone notes
Makefile          setup / lint / test / android-check / run targets
```

## Requirements

- macOS with Python 3.11+ and [uv](https://docs.astral.sh/uv/) (3.12 is used by default)
- JDK 17+ and the Android SDK (platform 37) for the app
- The AI API bridge running locally (`GET http://127.0.0.1:8791/health` → `{"ok": true}`)

## Getting started

```bash
make setup                       # creates mcp_server/.venv and backend/.venv
cp backend/.env.example backend/.env
cp mcp_server/.env.example mcp_server/.env
make init-data                   # creates an empty data/expenses.xlsx
make check                       # Python lint + tests
make android-check               # APK build + unit tests + Android Lint
make ai-health                   # is the AI API reachable?
make test-e2e                    # only the end-to-end tests (real processes over HTTP)
make test-live-ai                # optional: real AI calls (classification + full chat flow)
make run-mcp                     # MCP server on http://127.0.0.1:8101/mcp
make run-backend                 # http://127.0.0.1:8100/health (needs run-mcp for "ok")
```

Android: open `android/` in Android Studio, or run `cd android && ./gradlew installDebug`.
The app has Chat, History, Summary, Categories and Settings tabs. The debug app calls
`http://127.0.0.1:8100/`; forward the port to an emulator or USB device with:

```bash
adb reverse tcp:8100 tcp:8100
```

To use another address, put `API_BASE_URL=http://<host>:8100/` in `android/local.properties`.

## Configuration

| File | Purpose |
|---|---|
| `backend/.env` | `AI_API_BASE_URL`, `AI_MODEL` (default `claude-haiku-5-5`), `AI_EFFORT` (default `medium`), timeouts, `CONVERSATION_MAX_MESSAGES`, `CONFIRMATION_TTL_SECONDS`, `AI_REPLIES`, `MCP_SERVER_URL`, `MCP_TIMEOUT_SECONDS`, `MCP_CACHE_SECONDS`, `MCP_TOOL_ALLOWLIST` |
| `mcp_server/.env` | `EXPENSES_FILE`, `MCP_HOST`/`MCP_PORT`/`MCP_PATH`, `LOCK_TIMEOUT_SECONDS`, `MAX_BACKUPS` |
| `android/local.properties` | `sdk.dir`, `API_BASE_URL`, `RELEASE_API_BASE_URL` (HTTPS only) |

None of these files are committed. Only the `.env.example` templates are.

## Tests

| Layer | What is tested | How |
|---|---|---|
| Spreadsheet | CRUD, validation, locking, backups, read cache, manual edits | pytest on temporary files |
| MCP server | Tools, resources, prompts, errors, HTTP transport | real MCP client, in-process and over HTTP |
| Backend | MCP client, AI client, intent validation, chat and confirmation workflow, error format | real MCP server process, scripted AI |
| End to end | Add, confirm, history, summary, trend, update, delete, AI and MCP failures | MCP server + backend + scripted AI as separate processes, over HTTP |
| Android | API contract and error mapping, chat and summary view models, formatting | MockWebServer, fake repository |
| Live AI (opt-in) | Real intent classification and a full chat flow | `make test-live-ai` |

## Data and privacy

- `data/expenses.xlsx`, its lock file and backups are git-ignored. Never commit real transactions.
- Automated tests use temporary spreadsheets only.
- The Android app excludes its data from cloud backup and device transfer.

## Milestones

| # | Milestone | Status |
|---|---|---|
| 1 | Project setup and Git initialization | ✅ Done |
| 2 | Local spreadsheet repository (CRUD, validation, locking, backups) | ✅ Done |
| 3 | MCP server: tools, resources, prompts | ✅ Done |
| 4 | MCP client in the backend | ✅ Done |
| 5 | AI API integration and structured intents | ✅ Done |
| 6 | FastAPI orchestration and confirmation workflow | ✅ Done |
| 7 | Android application | ✅ Done |
| 8 | Analytics, polish, end-to-end tests | ✅ Done |

Every milestone ends with tests, lint, documentation updates and a conventional commit.
