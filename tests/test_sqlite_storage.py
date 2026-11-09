from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage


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
