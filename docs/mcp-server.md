# MCP server

`mcp_server/expense_mcp/`, built with the official MCP Python SDK 2.x (`MCPServer`, formerly `FastMCP`).

```bash
make run-mcp        # http://127.0.0.1:8101/mcp (Streamable HTTP)
```

| File | Contents |
|---|---|
| `server.py` | `create_server(repo)` and `main()` |
| `tools.py` | The 11 tools |
| `resources.py` | Read-only resources |
| `prompts.py` | Reusable prompts |
| `analytics.py` | Totals and summaries (plain functions) |
| `spreadsheet/` | The XLSX repository ([spreadsheet.md](spreadsheet.md)) |

## Tools

All tools return JSON objects (`structuredContent`).

| Tool | Arguments | Returns |
|---|---|---|
| `add_expense` | date, amount, category, description, currency=BDT, payment_method=Cash | `expense` |
| `list_expenses` | start_date, end_date, category, limit=50 | `count`, `expenses` |
| `get_expense` | expense_id | `expense` |
| `update_expense` | expense_id + any of date, amount, category, description, payment_method | `expense`, `previous` |
| `delete_expense` | expense_id, confirm | `deleted` |
| `search_expenses` | query, start_date, end_date, limit=50 | `count`, `expenses` |
| `get_total_expense` | start_date, end_date, category | `total`, `count` |
| `get_category_summary` | start_date, end_date | `total`, `count`, `categories` |
| `get_monthly_summary` | year, month | `total`, `count`, `average`, `highest`, `categories`, `daily` |
| `get_recent_expenses` | limit=5 | `count`, `expenses` |
| `get_spending_trend` | months=6 (1-24) | `months`: `[{month: "2026-12", total, count}]`, oldest first, empty months included |

`delete_expense` refuses to run unless `confirm=true`. This is a safety net: the backend asks
the user first (`POST /chat/confirm`, see [chat-api.md](chat-api.md)).

Errors come back as `isError: true` with a JSON body:

```json
{"code": "invalid_argument", "message": "Invalid arguments",
 "details": [{"field": "amount", "message": "must be greater than 0"}]}
```

Codes: `invalid_argument`, `not_found`, `duplicate_id`, `corrupt_record`,
`spreadsheet_format`, `spreadsheet_busy`, `confirmation_required`.

## Resources

| URI | Contents |
|---|---|
| `expense://all` | Every expense |
| `expense://recent` | 10 most recent |
| `expense://summary/monthly` | Current month summary |
| `expense://summary/monthly/{year}/{month}` | Any month (template) |
| `expense://summary/weekly` | Last 7 days with daily totals |
| `expense://categories` | Allowed categories and payment methods, spending per category |
| `expense://statistics` | All-time totals, highest/lowest, monthly totals, malformed row count |
| `expense://expenses/{expense_id}` | One expense (template) |

## Prompts

Every prompt includes the real spreadsheet data as JSON, and tells the model not to invent anything.

| Prompt | Arguments |
|---|---|
| `expense_analysis` | start_date, end_date (optional) |
| `monthly_report` | year, month |
| `budget_advisor` | monthly_budget (optional) |
| `unusual_expense_detection` | days=90. Pre-flags amounts at least 3× their category median. |
| `spending_summary` | start_date, end_date |

## Try it with MCP Inspector

```bash
make run-mcp
npx @modelcontextprotocol/inspector     # connect to http://127.0.0.1:8101/mcp (Streamable HTTP)
```
