"""Ask the AI to phrase the answer to a data question, based only on the tool result."""

import json
from typing import Any

from app.ai.client import AIClient

REPLY_SCHEMA = {
    "type": "object",
    "properties": {"message": {"type": "string"}},
    "required": ["message"],
    "additionalProperties": False,
}

SYSTEM = """\
You write the reply of a personal expense tracker app. Answer the user's question in one to
three short, friendly sentences, using ONLY the data given. Amounts are BDT: write them like
৳1,500. Do not list every transaction; the app shows them as cards. If the data is empty, say so.
"""

MAX_DATA_CHARS = 8000


async def compose_reply(ai: AIClient, question: str, tool: str, data: dict[str, Any]) -> str:
    payload = json.dumps(data, ensure_ascii=False)[:MAX_DATA_CHARS]
    prompt = f"User question: {question}\nTool used: {tool}\nResult (JSON):\n{payload}"
    result = await ai.generate(SYSTEM, prompt, REPLY_SCHEMA, effort="low")
    message = result.output.get("message")
    if not isinstance(message, str) or not message.strip():
        raise ValueError("empty reply")
    return message.strip()
