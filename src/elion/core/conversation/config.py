import os
from pathlib import Path

from elion.core.conversation.storage import (
    ConversationStorage,
    InMemoryConversationStorage,
)
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage


def get_database_path() -> str:
    """Retorna o caminho configurado para o banco de memória."""
    configured_path = os.getenv(
        "ELION_DATABASE_PATH",
        "data/elion_memory.db",
    )

    if not configured_path.strip():
        raise ValueError("ELION_DATABASE_PATH não pode ser vazio.")

    if configured_path == ":memory:":
        return configured_path

    return str(Path(configured_path))


def create_conversation_storage() -> ConversationStorage:
    """Cria o armazenamento conforme a configuração do ambiente."""
    backend = os.getenv(
        "ELION_STORAGE_BACKEND",
        "memory",
    ).strip().lower()

    if backend == "memory":
        return InMemoryConversationStorage()

    if backend == "sqlite":
        return SQLiteConversationStorage(get_database_path())

    raise ValueError(
        f"Armazenamento não reconhecido: {backend}. "
        "Use 'memory' ou 'sqlite'."
    )
