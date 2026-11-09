from threading import RLock

from elion.core.conversation.models import (
    ConversationMessage,
    ConversationSession,
)
from elion.core.conversation.storage import (
    ConversationStorage,
    InMemoryConversationStorage,
)


class SessionManager:
    """Gerencia sessões de conversa isoladas por usuário."""

    def __init__(
        self,
        max_messages: int = 20,
        storage: ConversationStorage | None = None,
    ):
        if not isinstance(max_messages, int) or isinstance(max_messages, bool):
            raise TypeError("max_messages precisa ser um número inteiro.")

        if max_messages < 2:
            raise ValueError("max_messages precisa ser pelo menos 2.")

        self.max_messages = max_messages
        self.storage = storage or InMemoryConversationStorage()
        self._lock = RLock()

    def get_or_create_main_session(
        self,
        user_id: str,
    ) -> ConversationSession:
        self._validate_user_id(user_id)

        with self._lock:
            session_id = self.storage.get_main_session_id(user_id)

            if session_id is not None:
                session = self.storage.get_session(session_id)
                if session is not None and session.user_id == user_id:
                    return session

            session = ConversationSession(user_id=user_id)
            self.storage.save_session(session)
            self.storage.set_main_session_id(
                user_id,
                session.session_id,
            )
            return session

    def create_session(self, user_id: str) -> ConversationSession:
        self._validate_user_id(user_id)

        with self._lock:
            session = ConversationSession(user_id=user_id)
            self.storage.save_session(session)
            return session

    def get_session(
        self,
        user_id: str,
        session_id: str,
    ) -> ConversationSession:
        self._validate_user_id(user_id)

        if not isinstance(session_id, str) or not session_id.strip():
            raise ValueError("session_id não pode ser vazio.")

        with self._lock:
            session = self.storage.get_session(session_id)

            if session is None or session.user_id != user_id:
                raise LookupError("Sessão não encontrada.")

            return session

    def add_message(
        self,
        user_id: str,
        session_id: str,
        message: ConversationMessage,
    ) -> None:
        with self._lock:
            session = self.get_session(user_id, session_id)
            session.add_message(message)

            if len(session.messages) > self.max_messages:
                del session.messages[:-self.max_messages]

                if session.messages and session.messages[0].role == "assistant":
                    session.messages.pop(0)

            self.storage.save_session(session)

    def get_history(
        self,
        user_id: str,
        session_id: str,
    ) -> list[ConversationMessage]:
        with self._lock:
            session = self.get_session(user_id, session_id)
            return list(session.messages)

    @staticmethod
    def _validate_user_id(user_id: str) -> None:
        if not isinstance(user_id, str) or not user_id.strip():
            raise ValueError("user_id não pode ser vazio.")
