# Android app

Kotlin + Jetpack Compose, MVVM with Hilt, Retrofit (kotlinx-serialization) and StateFlow.
The app only talks to the FastAPI backend ([chat-api.md](chat-api.md)); it never sees the
spreadsheet, the MCP server or the AI API.

## Screens

| Tab / screen | What it does | Backend call |
|---|---|---|
| Chat | Natural-language chat, expense cards, Confirm / Cancel for updates and deletes | `POST /chat`, `POST /chat/confirm` |
| History | Latest expenses, pull to refresh | `GET /expenses?limit=100` |
| Summary | Monthly total, count, average, highest expense, month switcher | `GET /expenses/summary` |
| Categories | Category totals with percentage bars for the chosen month | `GET /expenses/summary` |
| Settings | Backend / MCP / AI status, conversation ID, start a new conversation | `GET /health` |
| Expense detail | Opened by tapping any expense card | `GET /expenses/{id}` |

## Code layout

```text
app/src/main/java/com/ahsanlab/expensetracker/
  data/         Dtos.kt, ExpenseApi.kt (Retrofit), ExpenseRepository.kt, ConversationSession.kt
  di/           NetworkModule.kt (Json, OkHttp, Retrofit, repository binding)
  ui/           AppNavigation.kt, LoadState.kt, chat/, history/, summary/, detail/, settings/, components/
  util/         MoneyFormat.kt, DateFormat.kt
```

- `ExpenseRepository` turns HTTP and network failures into `ApiException` with a readable
  message (backend `{"error": {...}}` or `{"detail": {...}}`, 422, other statuses, server down).
- `ConversationSession` holds one conversation ID for the app; "Start new conversation" in
  Settings replaces it and clears the chat. Replies from the old conversation are ignored.
- The Confirm / Cancel buttons disappear only after the backend accepts the answer, so a
  failed request can be retried.

## Running

```bash
make run-mcp && make run-backend          # in two terminals
adb reverse tcp:8100 tcp:8100             # emulator or USB device
cd android && ./gradlew installDebug
```

The debug build calls `http://127.0.0.1:8100/` (cleartext is allowed in debug only). Set
`API_BASE_URL` in `android/local.properties` to use another address.

## Tests

`make android-check` builds the debug APK, runs the unit tests and Android Lint.

- `ExpenseApiTest`: the real Retrofit/OkHttp/JSON setup against MockWebServer (request
  paths and bodies, response parsing, error mapping, server down).
- `ChatViewModelTest`: chat flow with a fake repository (cards, confirmations, retries,
  failures, new conversation, stale replies).
- `MoneyFormatTest`, `DateFormatTest`.
