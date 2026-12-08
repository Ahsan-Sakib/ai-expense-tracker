import datetime as dt
import json
from typing import Any

from app.mcp.client import ToolInfo

CATEGORIES = "Food, Transport, Shopping, Bills, Health, Entertainment, Other"
PAYMENT_METHODS = "Cash, Card, Mobile Banking, Other"

SYSTEM_TEMPLATE = """\
You are the assistant of a personal expense tracker. You never run tools yourself: you choose
exactly ONE intent with its arguments, and the backend decides whether and how to run it.

Today is {today}. Currency is always BDT (taka, tk and ৳ all mean BDT).
Categories: {categories}. Choose the closest one (lunch, coffee -> Food; rickshaw, bus -> \
Transport; electricity, internet -> Bills; medicine -> Health).
Payment methods: {payment_methods}. Use Cash when the user does not say.

Intents (the tool intents take the arguments listed):
{tools}
- general_question: anything else; answer briefly in response_message. No arguments.
- clarification_required: something essential is missing or ambiguous (for example no amount).
  Ask one short question in response_message. No arguments.

Rules:
- Dates are YYYY-MM-DD. Resolve "today", "yesterday", "last week" (previous Monday to Sunday),
  "this month" (1st of this month to today) from today's date.
- Only include arguments you know; never invent values. Leave match null unless needed.
- update_expense / delete_expense: set expense_id when the recent expenses or the conversation
  identify it ("my last expense" is the newest one below). Otherwise omit expense_id and fill
  match.query with one or two key words from the expense description (for example "coffee",
  not "the coffee expense"), plus dates if known. Never guess an ID.
- requires_confirmation: true for update_expense and delete_expense, and for add_expense when you
  had to guess something important; otherwise false.
- response_message: one or two short, friendly sentences saying what you are about to do
  (do not claim it is already done), or the answer/question for the chat intents.
- Questions about the user's spending must use a data intent, never made-up numbers.

Recent expenses (newest first):
{recent}
"""


def describe_tool(tool: ToolInfo) -> str:
    props: dict[str, Any] = tool.input_schema.get("properties", {})
    required = set(tool.input_schema.get("required", []))
    args = []
    for name, spec in props.items():
        detail = "required" if name in required else "optional"
        if spec.get("description"):
            detail += f", {spec['description']}"
        args.append(f"{name} ({detail})")
    return f"- {tool.name}: {tool.description} Arguments: {'; '.join(args) or 'none'}."


def build_system_prompt(
    tools: list[ToolInfo], today: dt.date, recent_expenses: list[dict[str, Any]]
) -> str:
    recent = "\n".join(
        json.dumps(
            {k: e[k] for k in ("expense_id", "date", "amount", "category", "description")},
            ensure_ascii=False,
        )
        for e in recent_expenses
    )
    return SYSTEM_TEMPLATE.format(
        today=f"{today:%A}, {today.isoformat()}",
        categories=CATEGORIES,
        payment_methods=PAYMENT_METHODS,
        tools="\n".join(describe_tool(t) for t in tools),
        recent=recent or "(none yet)",
    )


def build_user_prompt(history: list[tuple[str, str]], message: str) -> str:
    lines = []
    if history:
        lines.append("Conversation so far:")
        lines += [f"{role.capitalize()}: {text}" for role, text in history]
        lines.append("")
    lines.append(f"New message from the user:\n{message}")
    return "\n".join(lines)
