"""The structured answer the AI must return, and its validation.

The AI only *proposes* an intent. Nothing runs until the backend has validated it here.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.ai.client import AIError
from app.mcp.client import ToolInfo

TOOL_INTENTS = (
    "add_expense",
    "list_expenses",
    "get_expense",
    "update_expense",
    "delete_expense",
    "search_expenses",
    "get_total_expense",
    "get_category_summary",
    "get_monthly_summary",
    "get_recent_expenses",
    "get_spending_trend",
)
CHAT_INTENTS = ("general_question", "clarification_required")
INTENTS = TOOL_INTENTS + CHAT_INTENTS
TARGET_INTENTS = ("update_expense", "delete_expense")


class ExpenseMatch(BaseModel):
    """Describes the expense to change when its ID is not known."""

    model_config = ConfigDict(extra="forbid")

    query: str = Field(min_length=1, max_length=100)
    start_date: str | None = None
    end_date: str | None = None


class IntentResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    intent: Literal[INTENTS]
    requires_confirmation: bool
    arguments: dict[str, Any]
    match: ExpenseMatch | None
    response_message: str = Field(min_length=1, max_length=2000)


INTENT_SCHEMA = IntentResponse.model_json_schema()


def parse_intent(output: dict[str, Any], tools: dict[str, ToolInfo]) -> IntentResponse:
    """Validate the AI output, then check its arguments against the MCP tool's input schema."""
    try:
        intent = IntentResponse.model_validate(output)
    except ValidationError as e:
        raise AIError("ai_invalid_output", f"The AI answer has the wrong shape: {e}") from None

    args = {k: v for k, v in intent.arguments.items() if v is not None}

    if intent.intent in CHAT_INTENTS:
        return intent.model_copy(update={"arguments": {}, "match": None})

    tool = tools.get(intent.intent)
    if tool is None:
        raise AIError("ai_invalid_output", f"Tool {intent.intent} is not available")

    allowed = set(tool.input_schema.get("properties", {}))
    required = set(tool.input_schema.get("required", []))

    unknown = set(args) - allowed
    if unknown:
        raise AIError("ai_invalid_output", f"Unknown arguments for {tool.name}: {sorted(unknown)}")

    if intent.intent in TARGET_INTENTS and "expense_id" not in args:
        if intent.match is None:
            raise AIError("ai_invalid_output", f"{tool.name} needs expense_id or match")
        required.discard("expense_id")

    missing = required - set(args)
    if missing:
        raise AIError("ai_invalid_output", f"Missing arguments for {tool.name}: {sorted(missing)}")

    match = intent.match if intent.intent in TARGET_INTENTS else None
    return intent.model_copy(update={"arguments": args, "match": match})
