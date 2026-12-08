import datetime as dt
from collections.abc import Callable

from app.ai.client import AIClient
from app.ai.prompts import build_system_prompt, build_user_prompt
from app.ai.schemas import INTENT_SCHEMA, IntentResponse, parse_intent
from app.mcp.client import MCPClient


def local_today() -> dt.date:
    return dt.datetime.now().astimezone().date()


class IntentClassifier:
    """Turns a user message into a validated intent. It never runs a tool."""

    def __init__(
        self, ai: AIClient, mcp: MCPClient, today: Callable[[], dt.date] = local_today
    ) -> None:
        self.ai = ai
        self.mcp = mcp
        self.today = today

    async def classify(self, message: str, history: list[tuple[str, str]]) -> IntentResponse:
        capabilities = await self.mcp.discover()
        recent = await self.mcp.read_resource("expense://recent")

        system = build_system_prompt(
            list(capabilities.tools.values()), self.today(), recent["expenses"]
        )
        prompt = build_user_prompt(history, message)

        result = await self.ai.generate(system, prompt, INTENT_SCHEMA)
        return parse_intent(result.output, capabilities.tools)
