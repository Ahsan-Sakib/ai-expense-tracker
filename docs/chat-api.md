# Chat API (backend)

Base URL in development: `http://127.0.0.1:8100`. Interactive docs: `/docs`.

| Method | Path | Purpose |
|---|---|---|
| POST | `/chat` | Send a message |
| POST | `/chat/confirm` | Confirm or cancel a pending operation |
| GET | `/expenses?start_date&end_date&category&limit` | Expense history (newest first) |
| GET | `/expenses/summary?year&month` | Monthly summary (default: current month), with `daily` totals |
| GET | `/expenses/trend?months=6` | Total and count per month for the last 1-24 months (including this one) |
| GET | `/expenses/{expense_id}` | One expense |
| GET | `/health` | Backend, MCP server and AI API status |

## Who decides what runs

The AI only proposes an intent. `app/services/chat.py` decides:

| Intent | What the backend does |
|---|---|
| Read tools (list, search, totals, summaries, recent, get) | Run now. The AI phrases the answer from the result (`AI_REPLIES`), with an exact summary as fallback. |
| `add_expense` | Run now, or ask for confirmation if the AI flagged a guess |
| `update_expense`, `delete_expense` | **Always** confirm first, whatever the AI says. The target is resolved to exactly one expense: by `expense_id`, or by searching for `match`. 0 matches → "couldn't find"; several → `needs_clarification` with the candidates. |
| `general_question`, `clarification_required` | Return the AI's message |

## POST /chat

```json
{"conversation_id": "conversation-001", "message": "Add 500 taka for lunch today"}
```

```json
{
  "conversation_id": "conversation-001",
  "message": "Added Lunch (৳500, Food, 08 Dec 2026) as EXP-004.",
  "action": {"type": "add_expense", "status": "completed"},
  "data": {"expense_id": "EXP-004", "date": "2026-12-08", "amount": 500.0, "currency": "BDT",
           "category": "Food", "description": "Lunch", "payment_method": "Cash", "...": "..."}
}
```

`action.status` is one of:

| Status | Meaning |
|---|---|
| `completed` | Done. `data` holds the expense or the tool result. |
| `pending_confirmation` | Nothing has changed yet. `confirmation` holds the ID and the proposed operation. |
| `needs_clarification` | The user must say more. `data.candidates` lists the matching expenses when there are several. |
| `cancelled` | The user declined a pending operation. |
| `failed` | The operation was rejected (e.g. invalid amount). `data.error` has the code and the field details. |

Pending confirmation:

```json
{
  "message": "Delete EXP-003: Electricity bill (৳1,500, Bills, 03 Mar 2025)?",
  "action": {"type": "delete_expense", "status": "pending_confirmation"},
  "data": {"expense_id": "EXP-003", "...": "..."},
  "confirmation": {
    "confirmation_id": "conf_3x9...",
    "expires_at": "2026-12-08T09:10:00Z",
    "tool": "delete_expense",
    "arguments": {"expense_id": "EXP-003"},
    "expense": {"expense_id": "EXP-003", "...": "..."}
  }
}
```

## POST /chat/confirm

```json
{"conversation_id": "conversation-001", "confirmation_id": "conf_3x9...", "confirmed": true}
```

- `confirmed: false` cancels. The response status is `cancelled`.
- A confirmation works **once**, only in its own conversation, and only for
  `CONFIRMATION_TTL_SECONDS` (default 600). Otherwise the response is **404** `confirmation_not_found`.
- If the MCP server is down at that moment, the response is 503. Nothing ran, so the same
  confirmation can be retried.

## Errors

Every error has the same shape:

```json
{"error": {"code": "mcp_unavailable", "message": "Cannot reach the MCP server at ..."}}
```

Invalid request bodies or query values add `details`:

```json
{"error": {"code": "invalid_request", "message": "Invalid request: message: String should have at least 1 character",
           "details": [{"field": "message", "message": "String should have at least 1 character"}]}}
```

| HTTP | Codes |
|---|---|
| 503 | `mcp_unavailable`, `mcp_timeout`, `spreadsheet_busy`, every `ai_*` error (AI down, usage limit, timeout) |
| 404 | `not_found` (GET /expenses/{id}), `confirmation_not_found` |
| 422 | `invalid_request` (request body or query), `invalid_argument`, `tool_error` |
| 409 | `duplicate_id`, `corrupt_record` |
| 500 | `internal_error`: an unexpected bug. Details are only logged, never sent. |

Inside `/chat`, tool errors are **not** HTTP errors: they come back as `status: "failed"` with
a readable message, so the chat can show them. If the AI's answer fails validation, the chat
gets `needs_clarification` ("Could you say it another way?").

## Conversation context

The last `CONVERSATION_MAX_MESSAGES` messages of each conversation are kept in memory: user
messages and the backend's final replies, including results like "Added … as EXP-004" and
candidate lists. That is how "the one with friends" resolves to an ID. Restarting the backend
clears the history and any pending confirmations.
