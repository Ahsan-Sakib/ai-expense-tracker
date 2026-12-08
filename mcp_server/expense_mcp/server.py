"""Expense MCP server.

Run:  cd mcp_server && .venv/bin/python -m expense_mcp.server
"""

import logging

from mcp.server.mcpserver import MCPServer

from expense_mcp import __version__
from expense_mcp.config import get_settings
from expense_mcp.prompts import register_prompts
from expense_mcp.resources import register_resources
from expense_mcp.spreadsheet import ExpenseRepository, repository_from_settings
from expense_mcp.tools import register_tools

INSTRUCTIONS = (
    "Personal expense tracker backed by a local spreadsheet. Amounts are in BDT and dates "
    "are YYYY-MM-DD. Only call delete_expense with confirm=true after the user has "
    "explicitly confirmed the deletion."
)


def create_server(repo: ExpenseRepository) -> MCPServer:
    mcp = MCPServer("expense-tracker", instructions=INSTRUCTIONS, version=__version__)
    register_tools(mcp, repo)
    register_resources(mcp, repo)
    register_prompts(mcp, repo)
    return mcp


def main() -> None:
    settings = get_settings()
    logging.basicConfig(
        level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    repo = repository_from_settings(settings)
    repo.initialize()
    logging.getLogger(__name__).info("Using spreadsheet %s", repo.path)
    create_server(repo).run(
        "streamable-http",
        host=settings.mcp_host,
        port=settings.mcp_port,
        streamable_http_path=settings.mcp_path,
    )


if __name__ == "__main__":
    main()
