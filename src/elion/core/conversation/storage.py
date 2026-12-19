from abc import ABC, abstractmethod
from dataclasses import replace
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
    def set_main_session_id(self, user_id: str, session_id: str) -> None:
        pass

    def close(self) -> None:
        """Libera os recursos do armazenamento, quando necessário."""
        pass

    @abstractmethod
    def delete_session(self, session_id: str) -> bool:
        pass

    @abstractmethod
    def delete_user(self, user_id: str) -> bool:
        pass


class InMemoryConversationStorage(ConversationStorage):
    """Armazenamento temporário de sessões em memória RAM."""

    def __init__(self):
        self._sessions = {}
        self._main_sessions = {}
        self._lock = RLock()

    def save_session(self, session):
        with self._lock:
            existing = self._sessions.get(session.session_id)
            if existing and existing.user_id != session.user_id:
                raise ValueError("A sessão já pertence a outro usuário.")
            self._sessions[session.session_id] = replace(
                session, messages=list(session.messages)
            )

    def get_session(self, session_id):
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            return replace(session, messages=list(session.messages))

    def get_main_session_id(self, user_id):
        with self._lock:
            return self._main_sessions.get(user_id)

    def set_main_session_id(self, user_id, session_id):
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or session.user_id != user_id:
                raise ValueError("A sessão não pertence ao usuário informado.")
            self._main_sessions[user_id] = session_id

    def delete_session(self, session_id):
        with self._lock:
            session = self._sessions.pop(session_id, None)
            if session is None:
                return False

            if self._main_sessions.get(session.user_id) == session_id:
                del self._main_sessions[session.user_id]

            return True

    def delete_user(self, user_id):
        with self._lock:
            ids = [
                sid for sid, session in self._sessions.items()
                if session.user_id == user_id
            ]

            for sid in ids:
                del self._sessions[sid]

            self._main_sessions.pop(user_id, None)
            return bool(ids)
