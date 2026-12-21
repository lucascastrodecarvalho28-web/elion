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


def test_api_e_handler_telegram_recebem_as_mesmas_instancias():
    from elion.interfaces.api.app import create_app
    from elion.interfaces.telegram import create_telegram_application

    with runtime.shared_runtime("mock") as assistant:
        api = create_app(assistant)
        with patch("elion.interfaces.telegram.Application") as builder:
            application = create_telegram_application(
                assistant, "ficticio", frozenset({123}), identity_resolver=lambda _: None
            )
            assert application is builder.builder.return_value.token.return_value.build.return_value
            handler = application.add_handler.call_args.args[0].callback.__self__
        assert handler.assistant is api.state.assistant is assistant
        assert handler.assistant.session_manager is api.state.assistant.session_manager
        assert handler.assistant.session_manager.storage is assistant.session_manager.storage
        assert handler.assistant.provider is api.state.assistant.provider


def test_falha_secundaria_de_fechamento_preserva_erro_inicial(caplog):
    original = RuntimeError("inicial")
    with (
        patch.object(runtime, "SQLiteConversationStorage") as storage,
        pytest.raises(RuntimeError) as caught,
    ):
        close = storage.return_value.close
        close.side_effect = OSError("detalhe-privado")
        with runtime.shared_runtime("mock"):
            raise original
    close.assert_called_once_with()
    assert caught.value is original
    assert caught.value.__context__ is caught.value.__cause__ is None
    assert "Falha secundária" in caplog.text
    assert "OSError" in caplog.text
    assert "detalhe-privado" not in caplog.text
