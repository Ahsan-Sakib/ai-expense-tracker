"""Milestone 1 checks: configuration and SDK availability."""

from pathlib import Path

import pytest
from pydantic import ValidationError

from expense_mcp.config import DEFAULT_EXPENSES_FILE, REPO_ROOT, Settings


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch):
    for name in ("EXPENSES_FILE", "MCP_HOST", "MCP_PORT", "MCP_PATH", "LOCK_TIMEOUT_SECONDS"):
        monkeypatch.delenv(name, raising=False)


def test_default_spreadsheet_lives_in_repo_data_dir():
    s = Settings(_env_file=None)
    assert s.expenses_file == DEFAULT_EXPENSES_FILE
    assert s.expenses_file.parent == REPO_ROOT / "data"
    assert s.lock_file.name == "expenses.xlsx.lock"
    assert s.backup_dir == REPO_ROOT / "data" / "backups"


def test_defaults_bind_to_loopback():
    s = Settings(_env_file=None)
    assert (s.mcp_host, s.mcp_port, s.mcp_path) == ("127.0.0.1", 8101, "/mcp")


def test_env_override(monkeypatch, tmp_path: Path):
    target = tmp_path / "custom.xlsx"
    monkeypatch.setenv("EXPENSES_FILE", str(target))
    monkeypatch.setenv("MCP_PORT", "9999")
    s = Settings(_env_file=None)
    assert s.expenses_file == target.resolve()
    assert s.mcp_port == 9999


@pytest.mark.parametrize(
    ("name", "value"),
    [("EXPENSES_FILE", "/tmp/expenses.csv"), ("MCP_PORT", "70000"), ("MCP_PATH", "mcp")],
)
def test_invalid_settings_rejected(monkeypatch, name, value):
    monkeypatch.setenv(name, value)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)


def test_mcp_sdk_server_api_available():
    # MCP Python SDK 2.x: FastMCP was renamed to MCPServer.
    from mcp.server.mcpserver import MCPServer

    server = MCPServer("probe")
    assert callable(server.tool) and callable(server.resource) and callable(server.prompt)
