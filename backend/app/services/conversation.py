"""In-memory conversation history: the last few messages per conversation.

History is lost when the backend restarts. That is enough for follow-ups like
"update it to 600" and keeps personal data out of extra files.
"""

from collections import OrderedDict, deque
from typing import Literal

Role = Literal["user", "assistant"]


class ConversationStore:
    def __init__(self, max_messages: int = 20, max_conversations: int = 500) -> None:
        self.max_messages = max_messages
        self.max_conversations = max_conversations
        self._conversations: OrderedDict[str, deque[tuple[Role, str]]] = OrderedDict()

    def history(self, conversation_id: str) -> list[tuple[Role, str]]:
        return list(self._conversations.get(conversation_id, ()))

    def add(self, conversation_id: str, role: Role, text: str) -> None:
        messages = self._conversations.get(conversation_id)
        if messages is None:
            messages = deque(maxlen=self.max_messages)
            self._conversations[conversation_id] = messages
        messages.append((role, text))
        self._conversations.move_to_end(conversation_id)
        while len(self._conversations) > self.max_conversations:
            self._conversations.popitem(last=False)

    def clear(self, conversation_id: str) -> None:
        self._conversations.pop(conversation_id, None)
