"""End to end over real HTTP, as the Android app uses it.

Three real processes: the MCP server (on a temporary spreadsheet), the FastAPI backend (uvicorn),
and a small scripted AI server that answers POST /generate with prepared intents. Nothing is
called in-process, so this covers configuration, transport and the JSON contract.
"""

import datetime as dt
import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from tests.mcp_process import REPO_ROOT, free_port, start_mcp_server, stop, wait_for_port

BACKEND_DIR = REPO_ROOT / "backend"
UVICORN = BACKEND_DIR / ".venv" / "bin" / "uvicorn"
CID = "android-e2e"


class ScriptedAIServer:
    """Answers each POST /generate with the next prepared intent and records the requests."""

    def __init__(self) -> None:
        self.intents: list[dict] = []
        self.requests: list[dict] = []
        server = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self._send(200, {"ok": True})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                server.requests.append(body)
                if not server.intents:
                    self._send(502, {"error": "no scripted answer left"})
                    return
                output = server.intents.pop(0)
                self._send(
                    200,
                    {
                        "output": output,
                        "model": "scripted",
                        "ms": 1,
                        "usage": {"input": 1, "output": 1},
                    },
                )

            def _send(self, status, body):
                data = json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def close(self) -> None:
        self.http.shutdown()
        self.http.server_close()


def intent(name, arguments=None, match=None, confirm=False):
    return {
        "intent": name,
        "requires_confirmation": confirm,
        "arguments": arguments or {},
        "match": match,
        "response_message": "Sure.",
    }


@pytest.fixture
def stack(tmp_path):
    """Start MCP server, AI server and backend; yield (backend client, ai, mcp process)."""
    ai = ScriptedAIServer()
    mcp_port, backend_port = free_port(), free_port()
    mcp = start_mcp_server(mcp_port, tmp_path / "e2e.xlsx")
    env = {
        **os.environ,
        "MCP_SERVER_URL": f"http://127.0.0.1:{mcp_port}/mcp",
        "AI_API_BASE_URL": ai.url,
        "AI_REPLIES": "false",
        "LOG_LEVEL": "WARNING",
    }
    backend = subprocess.Popen(
        [str(UVICORN), "app.main:app", "--host", "127.0.0.1", "--port", str(backend_port)],
        cwd=BACKEND_DIR,
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_port(backend_port)
        with httpx.Client(base_url=f"http://127.0.0.1:{backend_port}", timeout=30) as client:
            yield client, ai, mcp
    finally:
        stop(backend)
        if mcp.poll() is None:
            stop(mcp)
        ai.close()


def say(client, message):
    r = client.post("/chat", json={"conversation_id": CID, "message": message})
    assert r.status_code == 200, r.text
    return r.json()


def answer(client, body, confirmed=True):
    conf_id = body["confirmation"]["confirmation_id"]
    return client.post(
        "/chat/confirm",
        json={"conversation_id": CID, "confirmation_id": conf_id, "confirmed": confirmed},
    )


def test_full_expense_lifecycle(stack):
    client, ai, mcp = stack
    today = dt.date.today()
    health = client.get("/health").json()
    assert (health["status"], health["mcp_server"], health["ai_api"]) == ("ok", "ok", "ok")

    # Add: one runs immediately, one waits for confirmation.
    lunch = {"date": today.isoformat(), "amount": 500, "category": "Food", "description": "Lunch"}
    coffee = {"date": today.isoformat(), "amount": 200, "category": "Food", "description": "Coffee"}
    ai.intents += [intent("add_expense", lunch), intent("add_expense", coffee, confirm=True)]
    added = say(client, "Add 500 taka for lunch today")
    assert added["action"] == {"type": "add_expense", "status": "completed"}
    assert added["data"]["expense_id"] == "EXP-001"
    pending = say(client, "coffee 200 I think")
    assert pending["action"]["status"] == "pending_confirmation"
    assert client.get("/expenses").json()["count"] == 1  # nothing written before confirming
    assert answer(client, pending).json()["data"]["expense_id"] == "EXP-002"

    # History, details, summary and trend: the data the app screens show.
    history = client.get("/expenses", params={"limit": 100}).json()
    assert [e["description"] for e in history["expenses"]] == ["Coffee", "Lunch"]
    assert client.get("/expenses/EXP-001").json()["amount"] == 500
    summary = client.get("/expenses/summary").json()
    assert (summary["total"], summary["count"]) == (700, 2)
    assert summary["daily"] == [{"date": today.isoformat(), "total": 700}]
    assert summary["categories"] == [
        {"category": "Food", "total": 700, "count": 2, "percentage": 100.0}
    ]
    trend = client.get("/expenses/trend", params={"months": 2}).json()["months"]
    assert [m["total"] for m in trend] == [0, 700]

    # Update by description: resolved, confirmed, then written.
    ai.intents.append(intent("update_expense", {"amount": 550}, {"query": "lunch"}, confirm=True))
    update = say(client, "lunch was actually 550")
    assert update["confirmation"]["expense"]["expense_id"] == "EXP-001"
    assert client.get("/expenses/EXP-001").json()["amount"] == 500
    assert answer(client, update).json()["data"]["amount"] == 550

    # Delete: cancel keeps it, confirm removes it, a used confirmation is rejected.
    ai.intents += [intent("delete_expense", {"expense_id": "EXP-002"}, confirm=True)] * 2
    cancelled = answer(client, say(client, "delete the coffee"), confirmed=False).json()
    assert cancelled["action"]["status"] == "cancelled"
    assert client.get("/expenses").json()["count"] == 2
    delete = say(client, "delete the coffee")
    assert answer(client, delete).json()["action"]["status"] == "completed"
    again = answer(client, delete)
    assert (again.status_code, again.json()["error"]["code"]) == (404, "confirmation_not_found")
    assert client.get("/expenses/EXP-002").json()["error"]["code"] == "not_found"

    # The AI was asked only to classify messages (5 chat messages), never to run anything.
    assert len(ai.requests) == 5
    assert all(r["schema"]["properties"]["intent"] for r in ai.requests)

    # MCP server down: clean 503 errors, health reports it.
    stop(mcp)
    down = client.get("/expenses")
    assert (down.status_code, down.json()["error"]["code"]) == (503, "mcp_unavailable")
    health = client.get("/health").json()
    assert (health["status"], health["mcp_server"]) == ("degraded", "unavailable")


def test_ai_failure_and_bad_requests(stack):
    client, ai, _ = stack
    r = client.post("/chat", json={"conversation_id": CID, "message": "hi"})  # no intent scripted
    assert (r.status_code, r.json()["error"]["code"]) == (503, "ai_unavailable")

    r = client.post("/chat", json={"conversation_id": CID, "message": ""})
    assert (r.status_code, r.json()["error"]["code"]) == (422, "invalid_request")

    ai.intents.append({"intent": "drop_tables", "arguments": {}})
    assert say(client, "???")["action"]["status"] == "needs_clarification"
