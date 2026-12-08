"""End-to-end chat workflow: HTTP API -> scripted AI -> real MCP server -> temporary XLSX."""

import datetime as dt
import os

import httpx
import pytest

from app.ai.client import AIClient, AIError, AIResult
from app.ai.schemas import INTENT_SCHEMA
from app.config import Settings
from app.main import create_app
from app.mcp.client import MCPClient
from tests.mcp_process import free_port, start_mcp_server, stop

ALL_TOOLS = Settings(_env_file=None).allowed_tools
CID = "conversation-001"


def intent(name, arguments=None, match=None, confirm=False, message="Sure."):
    return {
        "intent": name,
        "requires_confirmation": confirm,
        "arguments": arguments or {},
        "match": match,
        "response_message": message,
    }


LUNCH = {"date": "2025-03-05", "amount": 500, "category": "Food", "description": "Lunch"}


class ScriptedAI(AIClient):
    """Plays back intents in order; answers reply requests with `reply` (or raises)."""

    def __init__(self, *intents, reply="AI reply.", reply_error=None):
        self.intents = list(intents)
        self.reply = reply
        self.reply_error = reply_error
        self.calls = []

    async def generate(self, system, prompt, schema, **kwargs):
        self.calls.append({"prompt": prompt, "schema": schema})
        if schema == INTENT_SCHEMA:
            output = self.intents.pop(0)
            if isinstance(output, Exception):
                raise output
            return AIResult(output, "claude-haiku-5-5", 1, 1, 1)
        if self.reply_error:
            raise self.reply_error
        return AIResult({"message": self.reply}, "claude-haiku-5-5", 1, 1, 1)

    async def is_available(self):
        return True

    async def close(self):
        pass


@pytest.fixture
async def mcp_url(tmp_path):
    port = free_port()
    proc = start_mcp_server(port, tmp_path / "chat.xlsx")
    url = f"http://127.0.0.1:{port}/mcp"
    mcp = MCPClient(url, allowed_tools=ALL_TOOLS)
    for date, amount, category, description in [
        ("2025-03-01", 200, "Food", "Coffee at office"),
        ("2025-03-02", 250, "Food", "Coffee with friends"),
        ("2025-03-03", 1500, "Bills", "Electricity bill"),
    ]:
        await mcp.call_tool(
            "add_expense",
            {"date": date, "amount": amount, "category": category, "description": description},
        )
    yield url
    stop(proc)


def make_app(mcp_url, ai, **settings):
    s = Settings(_env_file=None, mcp_server_url=mcp_url, **settings)
    return create_app(s, ai=ai)


def http(app) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def say(client, message, cid=CID):
    r = await client.post("/chat", json={"conversation_id": cid, "message": message})
    assert r.status_code == 200, r.text
    return r.json()


async def confirm(client, confirmation_id, confirmed=True, cid=CID):
    return await client.post(
        "/chat/confirm",
        json={"conversation_id": cid, "confirmation_id": confirmation_id, "confirmed": confirmed},
    )


# --------------------------------------------------------------------------- add


async def test_add_runs_immediately(mcp_url):
    ai = ScriptedAI(intent("add_expense", LUNCH))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "Add 500 taka for lunch")
        assert body["action"] == {"type": "add_expense", "status": "completed"}
        assert body["message"] == "Added Lunch (৳500, Food, 05 Mar 2025) as EXP-004."
        assert body["data"]["expense_id"] == "EXP-004"
        assert "confirmation" not in body

        listed = (await client.get("/expenses", params={"start_date": "2025-03-05"})).json()
        assert [e["description"] for e in listed["expenses"]] == ["Lunch"]


async def test_uncertain_add_waits_for_confirmation(mcp_url):
    ai = ScriptedAI(intent("add_expense", LUNCH, confirm=True))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "add 500 for something to eat?")
        assert body["action"]["status"] == "pending_confirmation"
        assert body["message"] == "Add Lunch (৳500, Food, 05 Mar 2025)?"
        assert (await client.get("/expenses")).json()["count"] == 3

        done = (await confirm(client, body["confirmation"]["confirmation_id"])).json()
        assert done["action"] == {"type": "add_expense", "status": "completed"}
        assert (await client.get("/expenses")).json()["count"] == 4


# --------------------------------------------------------------------------- delete / update


async def test_delete_always_needs_confirmation(mcp_url):
    # The AI says no confirmation is needed; the backend asks anyway.
    ai = ScriptedAI(intent("delete_expense", {"expense_id": "EXP-003"}, confirm=False))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "delete the electricity bill")
        assert body["action"] == {"type": "delete_expense", "status": "pending_confirmation"}
        assert body["message"] == "Delete EXP-003: Electricity bill (৳1,500, Bills, 03 Mar 2025)?"
        pending = body["confirmation"]
        assert pending["tool"] == "delete_expense"
        assert pending["expense"]["description"] == "Electricity bill"
        assert (await client.get("/expenses/EXP-003")).status_code == 200

        done = (await confirm(client, pending["confirmation_id"])).json()
        assert done["action"]["status"] == "completed"
        assert done["data"]["expense_id"] == "EXP-003"

        gone = await client.get("/expenses/EXP-003")
        assert gone.status_code == 404
        assert gone.json()["error"]["code"] == "not_found"


async def test_cancel_keeps_the_expense(mcp_url):
    ai = ScriptedAI(intent("delete_expense", {"expense_id": "EXP-001"}))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "delete my coffee at office")
        cancelled = (await confirm(client, body["confirmation"]["confirmation_id"], False)).json()
        assert cancelled["action"] == {"type": "delete_expense", "status": "cancelled"}
        assert (await client.get("/expenses/EXP-001")).status_code == 200


async def test_update_resolved_by_match(mcp_url):
    ai = ScriptedAI(intent("update_expense", {"amount": 1600}, match={"query": "electricity"}))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "the electricity bill was actually 1600")
        assert body["action"]["status"] == "pending_confirmation"
        assert body["confirmation"]["arguments"] == {"amount": 1600, "expense_id": "EXP-003"}
        assert "amount → ৳1,600" in body["message"]

        done = (await confirm(client, body["confirmation"]["confirmation_id"])).json()
        assert done["data"]["amount"] == 1600
        assert done["message"].startswith("Updated EXP-003")


async def test_ambiguous_match_asks_which_one(mcp_url):
    ai = ScriptedAI(
        intent("delete_expense", match={"query": "coffee"}),
        intent("delete_expense", {"expense_id": "EXP-002"}),
    )
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "delete the coffee expense")
        assert body["action"] == {"type": "delete_expense", "status": "needs_clarification"}
        assert [c["expense_id"] for c in body["data"]["candidates"]] == ["EXP-002", "EXP-001"]
        assert "EXP-001" in body["message"] and "EXP-002" in body["message"]
        assert "confirmation" not in body

        follow_up = await say(client, "the one with friends")
        assert follow_up["action"]["status"] == "pending_confirmation"
        assert follow_up["confirmation"]["expense"]["expense_id"] == "EXP-002"
        # The AI saw the candidate list when resolving the follow-up.
        assert "EXP-001 Coffee at office" in ai.calls[1]["prompt"]


async def test_no_match(mcp_url):
    ai = ScriptedAI(intent("delete_expense", match={"query": "pizza"}))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "delete the pizza")
        assert body["action"]["status"] == "needs_clarification"
        assert body["message"] == 'I couldn\'t find an expense matching "pizza".'


async def test_unknown_id(mcp_url):
    ai = ScriptedAI(intent("delete_expense", {"expense_id": "EXP-099"}))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "delete EXP-099")
        assert body["action"]["status"] == "failed"
        assert body["message"] == "I couldn't find that expense."


# --------------------------------------------------------------------------- confirmations


async def test_confirmation_is_single_use_and_scoped(mcp_url):
    ai = ScriptedAI(intent("delete_expense", {"expense_id": "EXP-001"}))
    async with http(make_app(mcp_url, ai)) as client:
        conf_id = (await say(client, "delete it"))["confirmation"]["confirmation_id"]

        other = await confirm(client, conf_id, cid="someone-else")
        assert other.status_code == 404
        assert other.json()["error"]["code"] == "confirmation_not_found"
        assert (await confirm(client, "conf_made_up")).status_code == 404

        assert (await confirm(client, conf_id)).status_code == 200
        assert (await confirm(client, conf_id)).status_code == 404


async def test_expired_confirmation(mcp_url):
    ai = ScriptedAI(intent("delete_expense", {"expense_id": "EXP-001"}))
    app = make_app(mcp_url, ai, confirmation_ttl_seconds=60)
    async with http(app) as client:
        conf_id = (await say(client, "delete it"))["confirmation"]["confirmation_id"]
        later = dt.datetime.now(dt.UTC) + dt.timedelta(minutes=2)
        app.state.chat.confirmations.now = lambda: later
        assert (await confirm(client, conf_id)).status_code == 404
        assert (await client.get("/expenses/EXP-001")).status_code == 200


async def test_confirmation_survives_mcp_outage():
    app = make_app("http://127.0.0.1:1/mcp", ScriptedAI())
    pending = app.state.chat.confirmations.create(CID, "delete_expense", {"expense_id": "EXP-1"})
    async with http(app) as client:
        r = await confirm(client, pending.confirmation_id)
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "mcp_unavailable"
    assert app.state.chat.confirmations.take(pending.confirmation_id, CID) is not None


# --------------------------------------------------------------------------- reads & replies


async def test_read_uses_ai_reply(mcp_url):
    ai = ScriptedAI(intent("get_total_expense"), reply="You spent ৳1,950 in total.")
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "how much have I spent?")
        assert body["action"] == {"type": "get_total_expense", "status": "completed"}
        assert body["message"] == "You spent ৳1,950 in total."
        assert body["data"]["total"] == 1950
        assert '"total": 1950' in ai.calls[1]["prompt"]


async def test_read_falls_back_to_plain_summary(mcp_url):
    ai = ScriptedAI(intent("get_total_expense"), reply_error=AIError("ai_timeout", "slow"))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "total?")
        assert body["message"] == "Total: ৳1,950 across 3 expense(s)."


async def test_ai_replies_can_be_switched_off(mcp_url):
    ai = ScriptedAI(intent("get_monthly_summary", {"year": 2025, "month": 3}))
    async with http(make_app(mcp_url, ai, ai_replies=False)) as client:
        body = await say(client, "March summary")
        assert body["message"].startswith("March 2025: ৳1,950 across 3 expenses")
        assert len(ai.calls) == 1


async def test_chat_intents(mcp_url):
    ai = ScriptedAI(
        intent("general_question", message="I track your expenses in BDT."),
        intent("clarification_required", message="How much was it?"),
    )
    async with http(make_app(mcp_url, ai)) as client:
        first = await say(client, "what can you do?")
        assert (first["action"]["status"], first["message"]) == (
            "completed",
            "I track your expenses in BDT.",
        )
        second = await say(client, "add lunch")
        assert second["action"] == {
            "type": "clarification_required",
            "status": "needs_clarification",
        }


async def test_history_includes_results(mcp_url):
    ai = ScriptedAI(intent("add_expense", LUNCH), intent("general_question", message="ok"))
    async with http(make_app(mcp_url, ai)) as client:
        await say(client, "Add 500 for lunch")
        await say(client, "thanks")
    assert "User: Add 500 for lunch" in ai.calls[1]["prompt"]
    assert "Assistant: Added Lunch (৳500, Food, 05 Mar 2025) as EXP-004." in ai.calls[1]["prompt"]


# --------------------------------------------------------------------------- errors


async def test_rejected_tool_arguments_are_explained(mcp_url):
    ai = ScriptedAI(intent("add_expense", LUNCH | {"amount": -5}))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "add -5 for lunch")
        assert body["action"]["status"] == "failed"
        assert body["message"] == "I couldn't do that: amount must be greater than 0."
        assert body["data"]["error"]["code"] == "invalid_argument"


async def test_invalid_ai_output_asks_to_rephrase(mcp_url):
    ai = ScriptedAI(intent("drop_tables"))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "???")
        assert body["action"] == {"type": "unknown", "status": "needs_clarification"}


async def test_ai_unavailable_returns_503(mcp_url):
    ai = ScriptedAI(AIError("ai_unavailable", "usage limit reached", 502))
    async with http(make_app(mcp_url, ai)) as client:
        r = await client.post("/chat", json={"conversation_id": CID, "message": "hi"})
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "ai_unavailable"


async def test_mcp_down_returns_503():
    async with http(make_app("http://127.0.0.1:1/mcp", ScriptedAI())) as client:
        r = await client.post("/chat", json={"conversation_id": CID, "message": "hi"})
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "mcp_unavailable"


@pytest.mark.parametrize(
    "body",
    [
        {"conversation_id": CID, "message": ""},
        {"conversation_id": "bad id!", "message": "hi"},
        {"message": "hi"},
        {"conversation_id": CID, "message": "x" * 1001},
    ],
)
async def test_request_validation(body):
    async with http(make_app("http://127.0.0.1:1/mcp", ScriptedAI())) as client:
        r = await client.post("/chat", json=body)
        assert r.status_code == 422
        error = r.json()["error"]
        assert error["code"] == "invalid_request"
        assert error["message"].startswith("Invalid request: ")
        assert error["details"][0]["field"] in ("conversation_id", "message")


async def test_unexpected_error_is_a_clean_500(mcp_url):
    app = make_app(mcp_url, ScriptedAI())

    async def broken(*args, **kwargs):
        raise RuntimeError("secret internal detail")

    app.state.mcp.call_tool = broken
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        r = await client.get("/expenses")
        assert r.status_code == 500
        assert r.json() == {
            "error": {"code": "internal_error", "message": "Something went wrong on the server."}
        }


# --------------------------------------------------------------------------- /expenses


async def test_expense_endpoints(mcp_url):
    async with http(make_app(mcp_url, ScriptedAI())) as client:
        food = (await client.get("/expenses", params={"category": "Food", "limit": 1})).json()
        assert [e["expense_id"] for e in food["expenses"]] == ["EXP-002"]

        one = (await client.get("/expenses/exp-003")).json()
        assert one["description"] == "Electricity bill"

        summary = (await client.get("/expenses/summary", params={"year": 2025, "month": 3})).json()
        assert (summary["total"], summary["count"]) == (1950, 3)

        bad = await client.get("/expenses/not-an-id")
        assert bad.status_code == 422
        assert bad.json()["error"]["code"] == "invalid_argument"

        assert (await client.get("/expenses", params={"limit": 0})).status_code == 422
        assert (await client.get("/expenses/summary", params={"month": 13})).status_code == 422

        daily = summary["daily"]
        assert daily[0] == {"date": "2025-03-01", "total": 200}

        trend = (await client.get("/expenses/trend", params={"months": 3})).json()
        assert len(trend["months"]) == 3
        assert all(m["total"] == 0 for m in trend["months"])  # seed data is from 2025
        assert (await client.get("/expenses/trend", params={"months": 30})).status_code == 422


async def test_trend_question_in_chat(mcp_url):
    ai = ScriptedAI(intent("get_spending_trend", {"months": 2}), reply_error=AIError("x", "y"))
    async with http(make_app(mcp_url, ai)) as client:
        body = await say(client, "How has my spending changed recently?")
        assert body["action"] == {"type": "get_spending_trend", "status": "completed"}
        assert body["message"].startswith("Spending by month: ")
        assert len(body["data"]["months"]) == 2


# --------------------------------------------------------------------------- live AI (opt-in)


@pytest.mark.skipif(not os.environ.get("RUN_LIVE_AI"), reason="set RUN_LIVE_AI=1 to call the AI")
async def test_live_ai_chat_flow(mcp_url):
    settings = Settings(mcp_server_url=mcp_url)
    async with http(create_app(settings)) as client:
        added = await say(client, "Add 500 taka for lunch today")
        assert added["action"]["type"] == "add_expense"
        assert added["action"]["status"] in ("completed", "pending_confirmation")

        total = await say(client, "How much have I spent on food in total?")
        assert total["action"]["status"] == "completed"
        assert "৳" in total["message"]

        ambiguous = await say(client, "Delete the coffee expense")
        assert ambiguous["action"]["status"] == "needs_clarification"

        chosen = await say(client, "The one with friends")
        assert chosen["action"]["status"] == "pending_confirmation"
        assert chosen["confirmation"]["expense"]["expense_id"] == "EXP-002"

        done = (await confirm(client, chosen["confirmation"]["confirmation_id"])).json()
        assert done["action"] == {"type": "delete_expense", "status": "completed"}
