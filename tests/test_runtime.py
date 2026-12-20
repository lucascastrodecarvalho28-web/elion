from unittest.mock import patch

import pytest

from elion import runtime
from elion.interfaces.telegram import TelegramInterface


@pytest.fixture(autouse=True)
def local_storage(monkeypatch):
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)


def test_interfaces_compartilham_assistente_gerenciador_e_historico():
    with runtime.shared_runtime("mock") as assistant:
        first = TelegramInterface(assistant, frozenset({123}))
        second = TelegramInterface(assistant, frozenset({456}))
        assert first.assistant is second.assistant is assistant
        manager = first.assistant.session_manager
        assert manager is second.assistant.session_manager
        storage = manager.storage
        assert storage is second.assistant.session_manager.storage
        assert assistant.memory_repository is None

        reply = first.assistant.process_message("Olá", user_id="lucas")
        session = second.assistant.session_manager.get_or_create_main_session("lucas")
        assert [item.content for item in session.messages] == ["Olá", reply]
        assert not storage._closed

    assert storage._closed


def test_repositorio_opcional_criado_uma_vez(monkeypatch):
    monkeypatch.setenv("ELION_MEMORY_DATABASE_URL", "presente")
    with patch.object(runtime, "MemoryRepository") as repository:
        with runtime.shared_runtime("mock") as assistant:
            assert assistant.memory_repository is repository.return_value
        repository.assert_called_once_with()


@pytest.mark.parametrize("component", ["SessionManager", "MemoryRepository", "ElionAssistant"])
def test_falha_na_montagem_fecha_sqlite(monkeypatch, component):
    monkeypatch.setenv("ELION_MEMORY_DATABASE_URL", "presente")
    with (
        patch.object(runtime, "SQLiteConversationStorage") as storage,
        patch.object(runtime, component, side_effect=RuntimeError("Falha simulada")),
        pytest.raises(RuntimeError, match="Falha simulada"),
    ):
        with runtime.shared_runtime("mock"):
            pytest.fail("O núcleo incompleto não pode ser entregue à interface")

    storage.return_value.close.assert_called_once_with()
