from abc import ABC, abstractmethod
from threading import RLock

from elion.core.conversation.models import ConversationSession


class ConversationStorage(ABC):
    """Interface para armazenamento de sessões."""

    @abstractmethod
    def save_session(self, session: ConversationSession) -> None:
        pass

    @abstractmethod
    def get_session(self, session_id: str) -> ConversationSession | None:
        pass

    @abstractmethod
    def get_main_session_id(self, user_id: str) -> str | None:
        pass

    @abstractmethod
    def set_main_session_id(
        self,
        user_id: str,
        session_id: str,
    ) -> None:
        pass


class InMemoryConversationStorage(ConversationStorage):
    """Armazenamento temporário de sessões em memória RAM."""

    def __init__(self):
        self._sessions: dict[str, ConversationSession] = {}
        self._main_sessions: dict[str, str] = {}
        self._lock = RLock()

    def save_session(self, session: ConversationSession) -> None:
        with self._lock:
            self._sessions[session.session_id] = session

    def get_session(self, session_id: str) -> ConversationSession | None:
        with self._lock:
            return self._sessions.get(session_id)

    def get_main_session_id(self, user_id: str) -> str | None:
        with self._lock:
            return self._main_sessions.get(user_id)

    def set_main_session_id(
        self,
        user_id: str,
        session_id: str,
    ) -> None:
        with self._lock:
            self._main_sessions[user_id] = session_id
