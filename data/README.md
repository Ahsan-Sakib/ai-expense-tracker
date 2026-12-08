# data/

Runtime storage for the expense spreadsheet. **Nothing in this folder except this
README and `.gitkeep` is ever committed** (see the root `.gitignore`).

| File | Owner | Purpose |
|---|---|---|
| `expenses.xlsx` | MCP server | The expense records (worksheet `Expenses`). Created on first run. |
| `expenses.xlsx.lock` | MCP server | Inter-process write lock. |
| `backups/` | MCP server | Copies taken before update/delete operations. |

Only the MCP server reads or writes these files. The FastAPI backend and the Android
app reach the data exclusively through MCP tools and resources.

Override the location with `EXPENSES_FILE=/absolute/path/expenses.xlsx` in
`mcp_server/.env`. Automated tests always use temporary files.
