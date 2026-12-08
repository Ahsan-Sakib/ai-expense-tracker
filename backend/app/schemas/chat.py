import datetime as dt
from typing import Any, Literal

from pydantic import BaseModel, Field

ConversationId = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9_.:-]+$")

Status = Literal[
    "completed",  # done (a tool ran, or the AI answered)
    "pending_confirmation",  # waiting for POST /chat/confirm
    "needs_clarification",  # the user must say more (missing info, several matches, ...)
    "cancelled",  # the user declined a pending operation
    "failed",  # the operation ran but was rejected (e.g. invalid amount)
]


class ChatRequest(BaseModel):
    conversation_id: str = ConversationId
    message: str = Field(min_length=1, max_length=1000)


class ConfirmRequest(BaseModel):
    conversation_id: str = ConversationId
    confirmation_id: str = Field(min_length=1, max_length=100)
    confirmed: bool = True


class Action(BaseModel):
    type: str
    status: Status


class PendingConfirmation(BaseModel):
    confirmation_id: str
    expires_at: dt.datetime
    tool: str
    arguments: dict[str, Any]
    expense: dict[str, Any] | None = None  # the current record, for update and delete


class ChatResponse(BaseModel):
    conversation_id: str
    message: str
    action: Action
    data: dict[str, Any] | None = None
    confirmation: PendingConfirmation | None = None
