# AI integration

The backend uses the existing AI API: the local Claude Code bridge at `AI_API_BASE_URL`
(default `http://127.0.0.1:8791`). No other LLM provider is used.

| File | Purpose |
|---|---|
| `backend/app/ai/client.py` | `AIClient`: HTTPX client for `POST /generate` |
| `backend/app/ai/schemas.py` | `IntentResponse` (what the AI must return) and `parse_intent` (validation) |
| `backend/app/ai/prompts.py` | System prompt built from the MCP tools; user prompt with history |
| `backend/app/services/conversation.py` | In-memory history per `conversation_id` |
| `backend/app/services/intent.py` | `IntentClassifier`: message → validated intent (never runs a tool) |

## Flow of one message

1. Discover the MCP tools (cached) and read `expense://recent` for context.
2. Build the system prompt: today's date, categories, payment methods, one line per tool
   generated from its MCP input schema, and the recent expenses.
3. Build the user prompt: the conversation so far, plus the new message.
4. `POST /generate` with `schema = IntentResponse.model_json_schema()`, the default model
   `claude-haiku-5-5` and effort `medium`.
5. `parse_intent` validates the answer:
   - Its shape (Pydantic, `extra="forbid"`, 12 allowed intents).
   - Its arguments against the tool's MCP input schema: no unknown arguments, all required
     arguments present.
   - `update_expense` and `delete_expense` need either `expense_id` or `match`.
6. Only a valid answer is stored in the conversation and returned. Executing it, including
   confirmations, is Milestone 6.

## AI answer format

```json
{
  "intent": "add_expense",
  "requires_confirmation": false,
  "arguments": {"date": "2026-12-08", "amount": 500, "currency": "BDT",
                "category": "Food", "description": "Lunch", "payment_method": "Cash"},
  "match": null,
  "response_message": "I'll add your lunch expense of 500 BDT."
}
```

`match` is `{"query", "start_date", "end_date"}`. It describes the expense to update or delete
when its ID isn't known ("delete the coffee expense"). The backend resolves it in Milestone 6
and asks for clarification if several expenses match.

## Errors

| `AIError.code` | Cause |
|---|---|
| `ai_bad_request` | HTTP 400 from the API |
| `ai_unavailable` | HTTP 502: Claude Code failed, not signed in, usage limit reached, or bridge timeout |
| `ai_http_error` | Any other non-200 status |
| `ai_unreachable` | Connection failed |
| `ai_timeout` | No answer within `AI_TIMEOUT_SECONDS` (connect: `AI_CONNECT_TIMEOUT_SECONDS`) |
| `ai_invalid_response` | Body isn't JSON, or `output`/`model`/`ms`/`usage` is missing or wrong |
| `ai_invalid_output` | The answer failed `parse_intent` |

Every successful call logs `model`, `effort`, `ms`, `tokens_in` and `tokens_out`. Prompts and
messages are never logged.

## Tests

- `tests/test_ai_client.py` uses HTTPX's `MockTransport` to cover the exact request body,
  success, 400, 502, other statuses, malformed bodies, connection errors and timeouts.
- `tests/test_intent.py` covers `parse_intent` against the real MCP tool schemas, the
  prompts, the conversation store, and the classifier (real MCP server, stand-in AI).
- **Live test (opt-in, uses your Claude plan):** `make test-live-ai` sends 4 real messages to
  the bridge. It checks dates (today, yesterday, last week), category and payment-method
  mapping, and delete resolution.
