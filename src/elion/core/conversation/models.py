from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import uuid4


@dataclass(frozen=True)
class ConversationMessage:
    """Representa uma mensagem dentro de uma conversa."""

    role: str
    content: str
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __post_init__(self):
        if self.role not in {"user", "assistant"}:
            raise ValueError("O papel da mensagem deve ser user ou assistant.")

        if not isinstance(self.content, str) or not self.content.strip():
            raise ValueError("O conteúdo da mensagem não pode ser vazio.")

        if not isinstance(self.created_at, datetime):
            raise TypeError("created_at precisa ser um datetime.")


@dataclass
class ConversationSession:
    """Representa uma sessão pertencente a um usuário."""

    user_id: str
    session_id: str = field(default_factory=lambda: str(uuid4()))
    messages: list[ConversationMessage] = field(default_factory=list)
    created_at: datetime = field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    def __post_init__(self):
        if not isinstance(self.user_id, str) or not self.user_id.strip():
            raise ValueError("user_id não pode ser vazio.")

        if not isinstance(self.session_id, str) or not self.session_id.strip():
            raise ValueError("session_id não pode ser vazio.")

    def add_message(self, message: ConversationMessage) -> None:
        if not isinstance(message, ConversationMessage):
            raise TypeError("A mensagem precisa ser ConversationMessage.")

        self.messages.append(message)
