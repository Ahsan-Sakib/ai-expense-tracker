"""Operations waiting for the user's explicit confirmation (in memory, single use)."""

import datetime as dt
import secrets
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Pending:
    confirmation_id: str
    conversation_id: str
    tool: str
    arguments: dict[str, Any]
    expense: dict[str, Any] | None
    expires_at: dt.datetime


def utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class ConfirmationStore:
    def __init__(self, ttl_seconds: int = 600, now: Callable[[], dt.datetime] = utc_now) -> None:
        self.ttl = dt.timedelta(seconds=ttl_seconds)
        self.now = now
        self._pending: dict[str, Pending] = {}

    def create(
        self,
        conversation_id: str,
        tool: str,
        arguments: dict[str, Any],
        expense: dict[str, Any] | None = None,
    ) -> Pending:
        self._drop_expired()
        pending = Pending(
            confirmation_id=f"conf_{secrets.token_urlsafe(16)}",
            conversation_id=conversation_id,
            tool=tool,
            arguments=arguments,
            expense=expense,
            expires_at=self.now() + self.ttl,
        )
        self._pending[pending.confirmation_id] = pending
        return pending

    def take(self, confirmation_id: str, conversation_id: str) -> Pending | None:
        """Remove and return the pending operation, if it exists, is fresh and belongs here."""
        self._drop_expired()
        pending = self._pending.get(confirmation_id)
        if pending is None or pending.conversation_id != conversation_id:
            return None
        del self._pending[confirmation_id]
        return pending

    def restore(self, pending: Pending) -> None:
        self._pending[pending.confirmation_id] = pending

    def _drop_expired(self) -> None:
        now = self.now()
        for key in [k for k, p in self._pending.items() if p.expires_at <= now]:
            del self._pending[key]
