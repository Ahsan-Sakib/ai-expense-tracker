import pytest

from tests.mcp_process import free_port, start_mcp_server, stop


@pytest.fixture(scope="session")
def mcp_url(tmp_path_factory) -> str:
    port = free_port()
    proc = start_mcp_server(port, tmp_path_factory.mktemp("mcp") / "expenses.xlsx")
    try:
        yield f"http://127.0.0.1:{port}/mcp"
    finally:
        stop(proc)
