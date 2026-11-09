import pytest

from elion.core.assistant import ElionAssistant
from elion.core.conversation.storage import InMemoryConversationStorage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage


def test_memory_is_default(monkeypatch):
    monkeypatch.delenv("ELION_STORAGE_BACKEND", raising=False)

    assistant = ElionAssistant()

    assert isinstance(
        assistant.session_manager.storage,
        InMemoryConversationStorage,
    )


def test_sqlite_can_be_enabled(monkeypatch, tmp_path):
    database = tmp_path / "elion.db"

    monkeypatch.setenv("ELION_STORAGE_BACKEND", "sqlite")
    monkeypatch.setenv("ELION_DATABASE_PATH", str(database))

    assistant = ElionAssistant()

    assert isinstance(
        assistant.session_manager.storage,
        SQLiteConversationStorage,
    )

    assistant.session_manager.storage.close()


def test_unknown_backend_is_rejected(monkeypatch):
    monkeypatch.setenv("ELION_STORAGE_BACKEND", "unknown")

    with pytest.raises(ValueError):
        ElionAssistant()
