"""Start the real server process and talk to it over Streamable HTTP."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest
from mcp import Client

MCP_SERVER_DIR = Path(__file__).resolve().parents[1]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_for_port(port: int, timeout: float = 15) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise TimeoutError(f"server did not start on port {port}")


@pytest.fixture
def server_url(tmp_path):
    port = free_port()
    env = {**os.environ, "EXPENSES_FILE": str(tmp_path / "http.xlsx"), "MCP_PORT": str(port)}
    proc = subprocess.Popen(
        [sys.executable, "-m", "expense_mcp.server"],
        cwd=MCP_SERVER_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_port(port)
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        proc.terminate()
        proc.wait(timeout=10)


async def test_streamable_http_end_to_end(server_url):
    async with Client(server_url) as client:
        assert len((await client.list_tools()).tools) == 11
        result = await client.call_tool(
            "add_expense",
            {
                "date": "2024-01-15",
                "amount": 1500,
                "category": "Bills",
                "description": "Electricity",
            },
        )
        assert not result.is_error
        assert result.structured_content["expense"]["expense_id"] == "EXP-001"
        total = await client.call_tool("get_total_expense", {})
        assert total.structured_content["total"] == 1500
