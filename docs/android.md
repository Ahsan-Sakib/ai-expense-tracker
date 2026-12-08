# Android app

Kotlin + Jetpack Compose, MVVM with Hilt, Retrofit (kotlinx-serialization) and StateFlow.
The app only talks to the FastAPI backend ([chat-api.md](chat-api.md)); it never sees the
spreadsheet, the MCP server or the AI API.

## Screens

| Tab / screen | What it does | Backend call |
|---|---|---|
| Chat | Natural-language chat, expense cards, Confirm / Cancel for updates and deletes | `POST /chat`, `POST /chat/confirm` |
| History | Latest expenses, pull to refresh | `GET /expenses?limit=100` |
| Summary | Monthly total, count, average, spending-per-day chart, highest expense, last-6-months chart, month switcher | `GET /expenses/summary`, `GET /expenses/trend` |
| Categories | Segmented bar of the month's split, then each category with its color, amount, share and count | `GET /expenses/summary` |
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
  message (the backend's `{"error": {...}}`, other statuses, server down).
- Loading errors show the message with a **Retry** button (History, Summary, Categories,
  expense details). Chat errors appear as red bubbles; a failed Confirm keeps its buttons.
- `ConversationSession` holds one conversation ID for the app; "Start new conversation" in
  Settings replaces it and clears the chat. Replies from the old conversation are ignored.
- The Confirm / Cancel buttons disappear only after the backend accepts the answer, so a
  failed request can be retried.

## Charts

`ui/components/Charts.kt` holds two small Compose charts (no chart library):

- `BarChart`: one series of thin bars with rounded tops on a baseline. Tap a bar to see its
  date or month and amount above the chart; the other bars dim. Bars are at most 32 dp wide.
- `SegmentedBar`: one whole split into parts with 2 dp gaps. The list below names each part
  with a color swatch, so color is never the only label.

Each category keeps the same color in every month (Food blue, Transport orange, Shopping aqua,
Bills yellow, Health pink, Entertainment green, Other violet). The light and dark sets were
checked for colorblind separation and contrast; dark mode uses its own set.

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
- `SummaryViewModelTest`: month and trend loading, month switching, error and retry, and
  zero-filled daily amounts.
- `MoneyFormatTest`, `DateFormatTest`.
