"""Chat orchestration: message -> AI intent -> backend decision -> MCP tool -> reply.

The backend decides, not the AI:
- reads run right away;
- add_expense runs right away unless the AI flagged it as uncertain;
- update_expense and delete_expense ALWAYS wait for POST /chat/confirm, after the target
  expense has been resolved to exactly one record.
"""

import logging
from typing import Any

from app.ai.client import AIClient, AIError
from app.ai.replies import compose_reply
from app.ai.schemas import TARGET_INTENTS, IntentResponse
from app.mcp.client import MCPClient, MCPToolError, MCPUnavailableError
from app.schemas.chat import Action, ChatResponse, PendingConfirmation, Status
from app.services import messages
from app.services.confirmations import ConfirmationStore, Pending
from app.services.conversation import ConversationStore
from app.services.intent import IntentClassifier

log = logging.getLogger(__name__)

WRITE_TOOLS = {"add_expense", "update_expense", "delete_expense"}
MAX_CANDIDATES = 5


class ConfirmationNotFound(Exception):
    pass


class NeedsClarification(Exception):
    def __init__(self, message: str, data: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.data = data


class ChatService:
    def __init__(
        self,
        classifier: IntentClassifier,
        mcp: MCPClient,
        ai: AIClient,
        conversations: ConversationStore,
        confirmations: ConfirmationStore,
        ai_replies: bool = True,
    ) -> None:
        self.classifier = classifier
        self.mcp = mcp
        self.ai = ai
        self.conversations = conversations
        self.confirmations = confirmations
        self.ai_replies = ai_replies

    # ---------------------------------------------------------------- POST /chat

    async def handle(self, conversation_id: str, message: str) -> ChatResponse:
        history = self.conversations.history(conversation_id)
        try:
            intent = await self.classifier.classify(message, history)
            response = await self._route(conversation_id, message, intent)
        except AIError as e:
            if e.code != "ai_invalid_output":
                raise
            log.warning("Rejected AI output: %s", e.message)
            response = self._response(
                conversation_id,
                "unknown",
                "needs_clarification",
                "Sorry, I didn't understand that. Could you say it another way?",
            )
        self._remember(conversation_id, message, response.message)
        return response

    async def _route(self, cid: str, message: str, intent: IntentResponse) -> ChatResponse:
        if intent.intent == "general_question":
            return self._response(cid, intent.intent, "completed", intent.response_message)
        if intent.intent == "clarification_required":
            return self._response(
                cid, intent.intent, "needs_clarification", intent.response_message
            )

        tool, args = intent.intent, dict(intent.arguments)
        try:
            if tool in TARGET_INTENTS:
                expense = await self._resolve_target(intent)
                args["expense_id"] = expense["expense_id"]
                return self._ask_confirmation(cid, tool, args, expense)
            if tool == "add_expense" and intent.requires_confirmation:
                return self._ask_confirmation(cid, tool, args, None)
            return await self._execute(cid, message, tool, args)
        except NeedsClarification as c:
            return self._response(cid, tool, "needs_clarification", c.message, c.data)
        except MCPToolError as e:
            return self._failed(cid, tool, e)

    async def _resolve_target(self, intent: IntentResponse) -> dict[str, Any]:
        """Find exactly one expense for update/delete, or ask the user to clarify."""
        if "expense_id" in intent.arguments:
            result = await self.mcp.call_tool(
                "get_expense", {"expense_id": intent.arguments["expense_id"]}
            )
            return result["expense"]

        match = intent.match
        search = {"query": match.query, "start_date": match.start_date, "end_date": match.end_date}
        search = {k: v for k, v in search.items() if v} | {"limit": MAX_CANDIDATES + 1}
        found = (await self.mcp.call_tool("search_expenses", search))["expenses"]

        if not found:
            raise NeedsClarification(f'I couldn\'t find an expense matching "{match.query}".')
        if len(found) > 1:
            candidates = found[:MAX_CANDIDATES]
            raise NeedsClarification(
                messages.candidates_question(match.query, candidates), {"candidates": candidates}
            )
        return found[0]

    def _ask_confirmation(
        self, cid: str, tool: str, args: dict[str, Any], expense: dict[str, Any] | None
    ) -> ChatResponse:
        pending = self.confirmations.create(cid, tool, args, expense)
        return self._response(
            cid,
            tool,
            "pending_confirmation",
            messages.confirmation_question(tool, args, expense),
            data=expense,
            confirmation=PendingConfirmation(
                confirmation_id=pending.confirmation_id,
                expires_at=pending.expires_at,
                tool=tool,
                arguments=args,
                expense=expense,
            ),
        )

    async def _execute(
        self, cid: str, question: str, tool: str, args: dict[str, Any]
    ) -> ChatResponse:
        result = await self.mcp.call_tool(tool, args)
        reply = messages.result_message(tool, result)
        if self.ai_replies and tool not in WRITE_TOOLS:
            try:
                reply = await compose_reply(self.ai, question, tool, result)
            except (AIError, ValueError) as e:
                log.warning("AI reply failed, using the plain summary: %s", e)
        return self._response(cid, tool, "completed", reply, display_data(tool, result))

    # ---------------------------------------------------------------- POST /chat/confirm

    async def confirm(self, cid: str, confirmation_id: str, confirmed: bool) -> ChatResponse:
        pending = self.confirmations.take(confirmation_id, cid)
        if pending is None:
            raise ConfirmationNotFound(confirmation_id)

        if not confirmed:
            response = self._response(cid, pending.tool, "cancelled", "Okay, I cancelled that.")
        else:
            response = await self._run_confirmed(cid, pending)
        self._remember(cid, "(confirmed)" if confirmed else "(cancelled)", response.message)
        return response

    async def _run_confirmed(self, cid: str, pending: Pending) -> ChatResponse:
        args = dict(pending.arguments)
        if pending.tool == "delete_expense":
            args["confirm"] = True
        try:
            result = await self.mcp.call_tool(pending.tool, args)
        except MCPToolError as e:
            return self._failed(cid, pending.tool, e)
        except MCPUnavailableError:
            self.confirmations.restore(pending)  # nothing ran, so it can be confirmed again
            raise
        return self._response(
            cid,
            pending.tool,
            "completed",
            messages.result_message(pending.tool, result),
            display_data(pending.tool, result),
        )

    # ---------------------------------------------------------------- helpers

    def _remember(self, cid: str, user_text: str, reply: str) -> None:
        self.conversations.add(cid, "user", user_text)
        self.conversations.add(cid, "assistant", reply)

    def _failed(self, cid: str, tool: str, e: MCPToolError) -> ChatResponse:
        text = messages.error_message(e.code, e.message, e.details)
        return self._response(cid, tool, "failed", text, {"error": e.to_dict()})

    @staticmethod
    def _response(
        cid: str,
        action: str,
        status: Status,
        message: str,
        data: dict[str, Any] | None = None,
        confirmation: PendingConfirmation | None = None,
    ) -> ChatResponse:
        return ChatResponse(
            conversation_id=cid,
            message=message,
            action=Action(type=action, status=status),
            data=data,
            confirmation=confirmation,
        )


def display_data(tool: str, result: dict[str, Any]) -> dict[str, Any]:
    if tool in ("add_expense", "get_expense", "update_expense"):
        return result["expense"]
    if tool == "delete_expense":
        return result["deleted"]
    return result
