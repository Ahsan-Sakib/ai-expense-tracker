"""Run the real MCP server (from mcp_server/.venv) as a subprocess on a temporary spreadsheet."""

import os
import socket
import subprocess
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MCP_SERVER_DIR = REPO_ROOT / "mcp_server"
MCP_PYTHON = MCP_SERVER_DIR / ".venv" / "bin" / "python"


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
    raise TimeoutError(f"MCP server did not start on port {port}")


def start_mcp_server(port: int, data_file: Path) -> subprocess.Popen:
    if not MCP_PYTHON.exists():
        pytest.fail("mcp_server/.venv is missing: run `make setup` first")
    env = {**os.environ, "EXPENSES_FILE": str(data_file), "MCP_PORT": str(port)}
    proc = subprocess.Popen(
        [str(MCP_PYTHON), "-m", "expense_mcp.server"],
        cwd=MCP_SERVER_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    wait_for_port(port)
    return proc


def stop(proc: subprocess.Popen) -> None:
    proc.terminate()
    proc.wait(timeout=10)
