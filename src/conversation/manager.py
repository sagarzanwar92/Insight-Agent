from datetime import datetime, timezone

from src.conversation.state import ConversationState


class ConversationManager:
    """In memory sessions for the single process demo."""

    def __init__(self):
        self._sessions: dict[str, ConversationState] = {}

    def get_or_create(self, conversation_id: str) -> ConversationState:
        state = self._sessions.get(conversation_id)
        if state is None:
            state = ConversationState(conversation_id=conversation_id)
            self._sessions[conversation_id] = state

        state.last_activity_at = datetime.now(timezone.utc)
        return state

    def save(self, state: ConversationState) -> None:
        state.last_activity_at = datetime.now(timezone.utc)
        self._sessions[state.conversation_id] = state

    def clear(self, conversation_id: str) -> None:
        self._sessions.pop(conversation_id, None)
