import os
import sqlite3
import stat
from contextlib import closing

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.providers.mock import MockAIProvider


def test_session_survives_storage_reopening(tmp_path):
    database = tmp_path / "elion.db"

    storage = SQLiteConversationStorage(str(database))
    manager = SessionManager(storage=storage)

    session = manager.get_or_create_main_session("lucas")
    manager.add_message(
        "lucas",
        session.session_id,
        ConversationMessage(role="user", content="Olá, ELION!"),
    )

    storage.close()

    new_storage = SQLiteConversationStorage(str(database))
    new_manager = SessionManager(storage=new_storage)

    recovered = new_manager.get_or_create_main_session("lucas")

    assert recovered.session_id == session.session_id
    assert recovered.messages[0].content == "Olá, ELION!"

    new_storage.close()


def test_users_have_separate_sessions(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    manager = SessionManager(storage=storage)

    lucas = manager.get_or_create_main_session("lucas")
    pedro = manager.get_or_create_main_session("pedro")

    assert lucas.session_id != pedro.session_id

    storage.close()


def test_user_cannot_access_another_users_session(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    manager = SessionManager(storage=storage)

    session = manager.get_or_create_main_session("lucas")

    try:
        manager.get_session("pedro", session.session_id)
        assert False, "O acesso deveria ter sido recusado."
    except LookupError:
        pass

    storage.close()


def test_multiple_sessions_per_user(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))
    manager = SessionManager(storage=storage)

    main = manager.get_or_create_main_session("lucas")
    secondary = manager.create_session("lucas")

    assert main.session_id != secondary.session_id
    assert manager.get_or_create_main_session("lucas").session_id == main.session_id

    storage.close()


def test_storage_rejects_session_owner_change(tmp_path):
    storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))

    manager = SessionManager(storage=storage)
    session = manager.get_or_create_main_session("lucas")

    session.user_id = "pedro"

    try:
        storage.save_session(session)
        assert False, "A alteração de proprietário deveria ser recusada."
    except ValueError:
        pass

    storage.close()


def test_falha_no_segundo_insert_desfaz_turno_e_libera_sessao(tmp_path):
    database = tmp_path / "elion.db"
    storage = SQLiteConversationStorage(str(database))
    with closing(SessionManager(storage=storage)) as manager:
        session = manager.get_or_create_main_session("lucas")
        assistant = ElionAssistant(provider=MockAIProvider(), session_manager=manager)
        first_response = assistant.process_message("Original", user_id="lucas")
        original = manager.get_history("lucas", session.session_id)
        assert [(item.role, item.content) for item in original] == [
            ("user", "Original"),
            ("assistant", first_response),
        ]

        with closing(sqlite3.connect(database)) as connection:
            connection.execute("""
                CREATE TRIGGER fail_assistant_insert
                BEFORE INSERT ON messages
                WHEN NEW.role = 'assistant'
                    AND NEW.content = 'Resposta simulada: Rejeitada'
                BEGIN
                    SELECT RAISE(ABORT, 'falha simulada no segundo INSERT');
                END
            """)
            connection.commit()

        with pytest.raises(sqlite3.IntegrityError, match="segundo INSERT"):
            assistant.process_message("Rejeitada", user_id="lucas")

        assert manager.get_history("lucas", session.session_id) == original
        assert not storage._connection.in_transaction

        accepted = assistant.process_message("Aceita", user_id="lucas")
        history = manager.get_history("lucas", session.session_id)
        assert history[:2] == original
        assert [(item.role, item.content) for item in history[2:]] == [
            ("user", "Aceita"),
            ("assistant", accepted),
        ]


@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX permissions not honored on Windows",
)
def test_database_file_is_created_with_owner_only_permissions(tmp_path):
    database = tmp_path / "elion.db"

    storage = SQLiteConversationStorage(str(database))
    storage.close()

    assert stat.S_IMODE(os.stat(database).st_mode) == 0o600


@pytest.mark.skipif(
    os.name == "nt",
    reason="POSIX permissions not honored on Windows",
)
def test_existing_database_file_permission_is_tightened(tmp_path):
    database = tmp_path / "elion.db"

    storage = SQLiteConversationStorage(str(database))
    manager = SessionManager(storage=storage)
    session = manager.get_or_create_main_session("lucas")
    manager.add_message(
        "lucas",
        session.session_id,
        ConversationMessage(role="user", content="Olá, ELION!"),
    )
    storage.close()

    os.chmod(database, 0o644)

    tightened = SQLiteConversationStorage(str(database))
    reopened_manager = SessionManager(storage=tightened)
    recovered = reopened_manager.get_or_create_main_session("lucas")

    assert recovered.session_id == session.session_id
    assert recovered.messages[0].content == "Olá, ELION!"
    assert stat.S_IMODE(os.stat(database).st_mode) == 0o600

    tightened.close()
