from concurrent.futures import ThreadPoolExecutor

import pytest

from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage, ConversationSession
from elion.core.conversation.storage import InMemoryConversationStorage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage


def test_concurrent_messages_preserve_complete_pairs(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    manager = SessionManager(max_messages=200, storage=storage)
    session = manager.get_or_create_main_session("lucas")

    def send_message(number):
        manager.add_messages(
            "lucas",
            session.session_id,
            [
                ConversationMessage(
                    role="user",
                    content=f"Mensagem {number}",
                ),
                ConversationMessage(
                    role="assistant",
                    content=f"Resposta {number}",
                ),
            ],
        )

    try:
        with ThreadPoolExecutor(max_workers=8) as executor:
            list(executor.map(send_message, range(25)))

        history = manager.get_history("lucas", session.session_id)

        assert len(history) == 50

        for index in range(0, len(history), 2):
            assert history[index].role == "user"
            assert history[index + 1].role == "assistant"
            number = history[index].content.removeprefix("Mensagem ")
            assert history[index + 1].content == f"Resposta {number}"
    finally:
        manager.close()


def test_failed_save_restores_original_history():
    storage = InMemoryConversationStorage()
    manager = SessionManager(storage=storage)
    session = manager.get_or_create_main_session("lucas")

    manager.add_message(
        "lucas",
        session.session_id,
        ConversationMessage(role="user", content="Mensagem original"),
    )

    original_save = storage.save_session

    def failing_save(session):
        raise RuntimeError("Falha simulada de armazenamento")

    storage.save_session = failing_save

    with pytest.raises(RuntimeError):
        manager.add_messages(
            "lucas",
            session.session_id,
            [
                ConversationMessage(role="user", content="Nova mensagem"),
                ConversationMessage(role="assistant", content="Nova resposta"),
            ],
        )

    storage.save_session = original_save

    history = manager.get_history("lucas", session.session_id)

    assert len(history) == 1
    assert history[0].content == "Mensagem original"


def test_sqlite_close_can_be_called_repeatedly(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))

    storage.close()
    storage.close()

    assert storage._closed is True


def test_manager_closes_its_storage(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    manager = SessionManager(storage=storage)

    manager.close()

    assert storage._closed is True


def test_storage_em_ram_isola_snapshots_na_leitura_e_na_gravacao():
    storage = InMemoryConversationStorage()
    session = ConversationSession(user_id="lucas")
    original = ConversationMessage(role="user", content="Original")
    session.add_message(original)
    storage.save_session(session)

    session.user_id = "ana"
    session.messages.clear()
    fetched = storage.get_session(session.session_id)
    assert fetched.user_id == "lucas"
    assert fetched.messages == [original]

    fetched.user_id = "pedro"
    fetched.messages.clear()
    second_read = storage.get_session(session.session_id)
    assert second_read.user_id == "lucas"
    assert second_read.messages == [original]
