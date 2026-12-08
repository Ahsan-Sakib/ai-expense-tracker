"""Intent schema, prompts, conversation context and the classifier."""

import datetime as dt
import os

import pytest

from app.ai.client import AIClient, AIError, AIResult
from app.ai.prompts import build_system_prompt, build_user_prompt
from app.ai.schemas import INTENT_SCHEMA, parse_intent
from app.config import Settings
from app.mcp.client import MCPClient
from app.services.conversation import ConversationStore
from app.services.intent import IntentClassifier

TODAY = dt.date(2026, 12, 8)
ALL_TOOLS = Settings(_env_file=None).allowed_tools


def answer(intent="add_expense", arguments=None, match=None, confirm=False, message="OK."):
    return {
        "intent": intent,
        "requires_confirmation": confirm,
        "arguments": arguments if arguments is not None else {},
        "match": match,
        "response_message": message,
    }


LUNCH = {"date": "2026-12-08", "amount": 500, "category": "Food", "description": "Lunch"}


@pytest.fixture
def mcp(mcp_url) -> MCPClient:
    return MCPClient(mcp_url, allowed_tools=ALL_TOOLS)


@pytest.fixture
async def tools(mcp):
    return (await mcp.discover()).tools


class FakeAI(AIClient):
    """Returns prepared outputs and records what it was asked."""

    def __init__(self, *outputs):
        self.outputs = list(outputs)
        self.calls = []

    async def generate(self, system, prompt, schema, **kwargs):
        self.calls.append({"system": system, "prompt": prompt, "schema": schema})
        return AIResult(self.outputs.pop(0), "claude-haiku-5-5", 10, 1, 1)


# --------------------------------------------------------------------------- parse_intent


async def test_valid_add_intent(tools):
    intent = parse_intent(answer(arguments=LUNCH | {"payment_method": None}), tools)
    assert intent.intent == "add_expense"
    assert intent.arguments == LUNCH  # nulls dropped


@pytest.mark.parametrize(
    "output",
    [
        answer(intent="drop_database"),
        {**answer(), "response_message": ""},
        {k: v for k, v in answer().items() if k != "requires_confirmation"},
        {**answer(), "extra": 1},
        {**answer(), "arguments": "amount=5"},
        "not even an object",
    ],
)
async def test_wrong_shape_is_rejected(tools, output):
    with pytest.raises(AIError) as exc:
        parse_intent(output, tools)
    assert exc.value.code == "ai_invalid_output"


async def test_unknown_argument_is_rejected(tools):
    with pytest.raises(AIError, match="Unknown arguments"):
        parse_intent(answer(arguments=LUNCH | {"sql": "DROP TABLE"}), tools)


async def test_missing_required_argument_is_rejected(tools):
    with pytest.raises(AIError, match="Missing arguments"):
        parse_intent(answer(arguments={"amount": 500}), tools)


async def test_update_needs_expense_id_or_match(tools):
    with pytest.raises(AIError, match="expense_id or match"):
        parse_intent(answer("update_expense", {"amount": 600}, confirm=True), tools)

    by_id = parse_intent(answer("update_expense", {"expense_id": "EXP-001", "amount": 600}), tools)
    assert by_id.match is None

    by_match = parse_intent(
        answer("delete_expense", {}, match={"query": "coffee"}, confirm=True), tools
    )
    assert by_match.match.query == "coffee"


async def test_tool_not_available(tools):
    limited = {k: v for k, v in tools.items() if k != "delete_expense"}
    with pytest.raises(AIError, match="not available"):
        parse_intent(answer("delete_expense", {"expense_id": "EXP-001"}), limited)


async def test_chat_intents_drop_arguments(tools):
    intent = parse_intent(
        answer("general_question", {"x": 1}, match={"query": "q"}, message="Hi!"), tools
    )
    assert (intent.arguments, intent.match, intent.response_message) == ({}, None, "Hi!")


def test_schema_lists_all_intents():
    assert len(INTENT_SCHEMA["properties"]["intent"]["enum"]) == 12
    assert set(INTENT_SCHEMA["required"]) == {
        "intent",
        "requires_confirmation",
        "arguments",
        "match",
        "response_message",
    }


# --------------------------------------------------------------------------- prompts & context


async def test_system_prompt_is_built_from_mcp_tools(tools):
    recent = [
        {
            "expense_id": "EXP-007",
            "date": "2026-12-07",
            "amount": 200,
            "category": "Food",
            "description": "Coffee",
            "currency": "BDT",
        }
    ]
    text = build_system_prompt(list(tools.values()), TODAY, recent)
    assert "Today is Tuesday, 2026-12-08" in text
    for name in ALL_TOOLS:
        assert f"- {name}:" in text
    assert "date (required, ISO date YYYY-MM-DD)" in text
    assert '"expense_id": "EXP-007"' in text
    assert "Food, Transport, Shopping, Bills, Health, Entertainment, Other" in text


def test_user_prompt_includes_history():
    text = build_user_prompt(
        [("user", "Add 500 for lunch"), ("assistant", "Added.")], "make it 600"
    )
    assert text.splitlines() == [
        "Conversation so far:",
        "User: Add 500 for lunch",
        "Assistant: Added.",
        "",
        "New message from the user:",
        "make it 600",
    ]
    assert build_user_prompt([], "hi") == "New message from the user:\nhi"


def test_conversation_store_limits():
    store = ConversationStore(max_messages=3, max_conversations=2)
    for i in range(5):
        store.add("a", "user", f"m{i}")
    assert [t for _, t in store.history("a")] == ["m2", "m3", "m4"]

    store.add("b", "user", "x")
    store.add("c", "user", "y")  # evicts "a", the least recently used
    assert store.history("a") == []
    assert store.history("b") == [("user", "x")]
    store.clear("b")
    assert store.history("b") == []


# --------------------------------------------------------------------------- classifier


async def test_classifier_uses_mcp_context_and_remembers_the_conversation(mcp):
    await mcp.call_tool("add_expense", LUNCH | {"date": "2024-05-01", "description": "Context tea"})
    ai = FakeAI(
        answer(arguments=LUNCH, message="I'll add 500 BDT for lunch."),
        answer("update_expense", {"expense_id": "EXP-001", "amount": 600}, confirm=True),
    )
    classifier = IntentClassifier(ai, mcp, ConversationStore(), today=lambda: TODAY)

    first = await classifier.classify("c1", "Add 500 taka for lunch today")
    assert first.intent == "add_expense"
    assert "Context tea" in ai.calls[0]["system"]
    assert ai.calls[0]["schema"] == INTENT_SCHEMA

    second = await classifier.classify("c1", "make it 600")
    assert second.requires_confirmation is True
    assert "User: Add 500 taka for lunch today" in ai.calls[1]["prompt"]
    assert "Assistant: I'll add 500 BDT for lunch." in ai.calls[1]["prompt"]


async def test_invalid_ai_output_is_not_remembered(mcp):
    store = ConversationStore()
    classifier = IntentClassifier(FakeAI(answer(intent="hack")), mcp, store)
    with pytest.raises(AIError):
        await classifier.classify("c2", "do something")
    assert store.history("c2") == []


# --------------------------------------------------------------------------- live AI (opt-in)


@pytest.mark.skipif(not os.environ.get("RUN_LIVE_AI"), reason="set RUN_LIVE_AI=1 to call the AI")
async def test_live_ai_classifies_real_messages(mcp):
    settings = Settings()
    ai = AIClient(str(settings.ai_api_base_url), effort="low")
    classifier = IntentClassifier(ai, mcp, ConversationStore(), today=lambda: TODAY)
    try:
        add = await classifier.classify("live", "Add 500 taka for lunch today")
        assert add.intent == "add_expense"
        assert add.arguments["amount"] == 500
        assert add.arguments["category"] == "Food"
        assert add.arguments["date"] == "2026-12-08"

        coffee = await classifier.classify("live2", "I spent 200 tk on coffee yesterday by bKash")
        assert coffee.arguments["date"] == "2026-12-07"
        assert coffee.arguments.get("payment_method") == "Mobile Banking"

        total = await classifier.classify("live3", "How much did I spend on food last week?")
        assert total.intent in ("get_total_expense", "get_category_summary")
        assert total.arguments.get("start_date") == "2026-11-30"

        delete = await classifier.classify("live4", "Delete the coffee expense")
        assert delete.intent in ("delete_expense", "clarification_required")
    finally:
        await ai.close()
