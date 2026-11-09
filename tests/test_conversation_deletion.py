import pytest

from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage


@pytest.fixture(params=["memory", "sqlite"])
def manager_and_storage(request, tmp_path):
    if request.param == "memory":
        from elion.core.conversation.storage import InMemoryConversationStorage
        storage = InMemoryConversationStorage()
    else:
        storage = SQLiteConversationStorage(str(tmp_path / "elion.db"))

    manager = SessionManager(storage=storage)
    yield manager, storage

    if isinstance(storage, SQLiteConversationStorage):
        storage.close()


def test_user_can_delete_own_session(manager_and_storage):
    manager, _ = manager_and_storage
    session = manager.get_or_create_main_session("lucas")

    assert manager.delete_session("lucas", session.session_id)

    with pytest.raises(LookupError):
        manager.get_session("lucas", session.session_id)


def test_user_cannot_delete_another_users_session(manager_and_storage):
    manager, _ = manager_and_storage
    session = manager.get_or_create_main_session("lucas")

    with pytest.raises(LookupError):
        manager.delete_session("pedro", session.session_id)

    assert manager.get_session("lucas", session.session_id)


def test_deleting_user_removes_all_sessions(manager_and_storage):
    manager, _ = manager_and_storage
    main = manager.get_or_create_main_session("lucas")
    secondary = manager.create_session("lucas")

    manager.add_message(
        "lucas",
        main.session_id,
        ConversationMessage(role="user", content="Mensagem privada"),
    )

    assert manager.delete_user("lucas")

    with pytest.raises(LookupError):
        manager.get_session("lucas", main.session_id)

    with pytest.raises(LookupError):
        manager.get_session("lucas", secondary.session_id)


def test_deleting_user_preserves_other_users(manager_and_storage):
    manager, _ = manager_and_storage
    manager.get_or_create_main_session("lucas")
    pedro = manager.get_or_create_main_session("pedro")

    manager.delete_user("lucas")

    assert manager.get_session("pedro", pedro.session_id).user_id == "pedro"


def test_deleting_main_session_allows_recreation(manager_and_storage):
    manager, _ = manager_and_storage
    original = manager.get_or_create_main_session("lucas")

    manager.delete_session("lucas", original.session_id)
    recreated = manager.get_or_create_main_session("lucas")

    assert recreated.session_id != original.session_id
