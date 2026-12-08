"""MCP client against the real MCP server process (see conftest.py)."""

import socket

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.mcp.client import MCPClient, MCPNotAllowedError, MCPToolError, MCPUnavailableError
from tests.mcp_process import free_port, start_mcp_server, stop

ALL_TOOLS = Settings(_env_file=None).allowed_tools


def lunch(**overrides):
    args = {"date": "2024-03-10", "amount": 500, "category": "Food", "description": "Lunch"}
    return args | overrides


@pytest.fixture
def client(mcp_url) -> MCPClient:
    return MCPClient(mcp_url, allowed_tools=ALL_TOOLS, timeout=10)


# --------------------------------------------------------------------------- discovery


async def test_discovers_tools_resources_and_prompts(client):
    caps = await client.discover()
    assert set(caps.tools) == ALL_TOOLS
    assert caps.tools["delete_expense"].destructive is True
    assert caps.tools["get_expense"].read_only is True
    assert caps.tools["add_expense"].input_schema["required"] == [
        "date",
        "amount",
        "category",
        "description",
    ]
    assert "expense://statistics" in caps.resources
    assert "expense://summary/monthly/{year}/{month}" in caps.resource_templates
    assert {"name": "year", "required": True} in caps.prompts["monthly_report"].arguments


async def test_discovery_is_cached(client):
    first = await client.discover()
    assert await client.discover() is first
    assert await client.discover(refresh=True) is not first


async def test_tools_outside_the_allowlist_are_hidden_and_refused(mcp_url):
    client = MCPClient(mcp_url, allowed_tools=ALL_TOOLS - {"delete_expense"})
    assert "delete_expense" not in {t.name for t in await client.list_tools()}
    with pytest.raises(MCPNotAllowedError) as exc:
        await client.call_tool("delete_expense", {"expense_id": "EXP-001", "confirm": True})
    assert exc.value.code == "tool_not_allowed"


# --------------------------------------------------------------------------- tools


async def test_call_tool_returns_structured_result(client):
    added = await client.call_tool("add_expense", lunch(description="Client test lunch"))
    expense_id = added["expense"]["expense_id"]
    got = await client.call_tool("get_expense", {"expense_id": expense_id})
    assert got["expense"]["description"] == "Client test lunch"
    assert got["expense"]["amount"] == 500


async def test_update_and_delete_through_mcp(client):
    expense_id = (await client.call_tool("add_expense", lunch()))["expense"]["expense_id"]
    updated = await client.call_tool("update_expense", {"expense_id": expense_id, "amount": 650})
    assert (updated["previous"]["amount"], updated["expense"]["amount"]) == (500, 650)

    with pytest.raises(MCPToolError) as exc:
        await client.call_tool("delete_expense", {"expense_id": expense_id})
    assert exc.value.code == "confirmation_required"

    await client.call_tool("delete_expense", {"expense_id": expense_id, "confirm": True})
    with pytest.raises(MCPToolError) as exc:
        await client.call_tool("get_expense", {"expense_id": expense_id})
    assert exc.value.code == "not_found"


async def test_validation_errors_are_parsed(client):
    with pytest.raises(MCPToolError) as exc:
        await client.call_tool("add_expense", lunch(amount=-5))
    assert exc.value.code == "invalid_argument"
    assert exc.value.details == [{"field": "amount", "message": "must be greater than 0"}]


async def test_schema_errors_from_the_sdk_are_reported(client):
    with pytest.raises(MCPToolError) as exc:
        await client.call_tool("get_monthly_summary", {"year": "soon", "month": 1})
    assert exc.value.code == "tool_error"
    assert "year" in exc.value.message


async def test_summary_tool(client):
    await client.call_tool(
        "add_expense", lunch(date="2024-02-05", amount=120, category="Transport")
    )
    summary = await client.call_tool("get_monthly_summary", {"year": 2024, "month": 2})
    assert summary["count"] == 1
    assert summary["categories"][0]["category"] == "Transport"


# --------------------------------------------------------------------------- resources & prompts


async def test_read_resource(client):
    stats = await client.read_resource("expense://statistics")
    assert {"total", "count", "monthly_totals"} <= stats.keys()
    month = await client.read_resource("expense://summary/monthly/2024/3")
    assert month["month"] == 3


async def test_only_expense_resources_can_be_read(client):
    with pytest.raises(MCPNotAllowedError):
        await client.read_resource("file:///etc/passwd")
    with pytest.raises(MCPToolError):
        await client.read_resource("expense://does-not-exist")


async def test_get_prompt_contains_real_data(client):
    await client.call_tool("add_expense", lunch(date="2024-01-20", description="Prompt test"))
    text = await client.get_prompt("monthly_report", {"year": 2024, "month": 1})
    assert "January 2024" in text
    assert "Prompt test" in text


async def test_unknown_prompt(client):
    with pytest.raises(MCPToolError):
        await client.get_prompt("no_such_prompt")


# --------------------------------------------------------------------------- failures


async def test_server_down_is_reported_as_unavailable():
    client = MCPClient("http://127.0.0.1:1/mcp", allowed_tools=ALL_TOOLS, timeout=5)
    with pytest.raises(MCPUnavailableError) as exc:
        await client.call_tool("get_recent_expenses")
    assert exc.value.code == "mcp_unavailable"
    assert await client.ping() is False


async def test_silent_server_times_out():
    with socket.socket() as silent:
        silent.bind(("127.0.0.1", 0))
        silent.listen()
        url = f"http://127.0.0.1:{silent.getsockname()[1]}/mcp"
        client = MCPClient(url, allowed_tools=ALL_TOOLS, timeout=0.5)
        with pytest.raises(MCPUnavailableError) as exc:
            await client.discover()
    assert exc.value.code == "mcp_timeout"


def test_health_reports_live_mcp_server(mcp_url):
    settings = Settings(
        _env_file=None, mcp_server_url=mcp_url, ai_api_base_url="http://127.0.0.1:1"
    )
    with TestClient(create_app(settings)) as http:
        body = http.get("/health").json()
    assert (body["mcp_server"], body["ai_api"], body["status"]) == ("ok", "unavailable", "degraded")


async def test_client_recovers_when_the_mcp_server_restarts(tmp_path):
    port = free_port()
    data = tmp_path / "restart.xlsx"
    client = MCPClient(f"http://127.0.0.1:{port}/mcp", allowed_tools=ALL_TOOLS, timeout=5)

    proc = start_mcp_server(port, data)
    await client.call_tool("add_expense", lunch())
    stop(proc)

    with pytest.raises(MCPUnavailableError):
        await client.call_tool("get_total_expense")

    proc = start_mcp_server(port, data)
    try:
        assert (await client.call_tool("get_total_expense"))["total"] == 500
    finally:
        stop(proc)
