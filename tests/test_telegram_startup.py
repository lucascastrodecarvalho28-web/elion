from unittest.mock import Mock, patch

import pytest

import main_telegram


def configure_environment(monkeypatch):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "123456:TEST_TOKEN")
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123,456")
    monkeypatch.setenv("ELION_PROVIDER", "mock")
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")


def test_inicializador_exige_token(monkeypatch):
    monkeypatch.delenv("ELION_TELEGRAM_BOT_TOKEN", raising=False)
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123")
    monkeypatch.setenv("ELION_PROVIDER", "mock")

    with pytest.raises(ValueError, match="BOT_TOKEN"):
        main_telegram.iniciar_elion_telegram()


def test_inicializador_exige_usuarios_autorizados(monkeypatch):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "token-teste")
    monkeypatch.delenv("ELION_TELEGRAM_ALLOWED_USERS", raising=False)
    monkeypatch.setenv("ELION_PROVIDER", "mock")

    with pytest.raises(ValueError):
        main_telegram.iniciar_elion_telegram()


def test_inicializador_exige_provedor(monkeypatch):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "token-teste")
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123")
    monkeypatch.delenv("ELION_PROVIDER", raising=False)

    with pytest.raises(ValueError, match="ELION_PROVIDER"):
        main_telegram.iniciar_elion_telegram()


def test_inicializador_rejeita_provedor_desconhecido(monkeypatch):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "token-teste")
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123")
    monkeypatch.setenv("ELION_PROVIDER", "inexistente")

    with pytest.raises(ValueError, match="Provedor inválido"):
        main_telegram.iniciar_elion_telegram()


def test_inicializador_cria_aplicacao_e_fecha_memoria(monkeypatch):
    configure_environment(monkeypatch)

    provider = Mock()
    storage = Mock()
    session_manager = Mock()
    application = Mock()

    with (
        patch.object(main_telegram, "create_provider", return_value=provider) as create_provider,
        patch.object(main_telegram, "SQLiteConversationStorage", return_value=storage) as create_storage,
        patch.object(main_telegram, "SessionManager", return_value=session_manager) as create_manager,
        patch.object(main_telegram, "create_telegram_application", return_value=application) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_provider.assert_called_once_with("mock")
    create_storage.assert_called_once_with(":memory:")
    create_manager.assert_called_once_with(storage=storage)
    create_application.assert_called_once()

    application.run_polling.assert_called_once()
    session_manager.close.assert_called_once()


def test_inicializador_fecha_memoria_se_polling_falhar(monkeypatch):
    configure_environment(monkeypatch)

    storage = Mock()
    session_manager = Mock()
    application = Mock()
    application.run_polling.side_effect = RuntimeError("Falha simulada")

    with (
        patch.object(main_telegram, "create_provider", return_value=Mock()),
        patch.object(main_telegram, "SQLiteConversationStorage", return_value=storage),
        patch.object(main_telegram, "SessionManager", return_value=session_manager),
        patch.object(main_telegram, "create_telegram_application", return_value=application),
    ):
        with pytest.raises(RuntimeError, match="Falha simulada"):
            main_telegram.iniciar_elion_telegram()

    session_manager.close.assert_called_once()


def test_inicializador_cria_assistente_com_memory_repository(monkeypatch):
    configure_environment(monkeypatch)
    monkeypatch.setenv("ELION_MEMORY_DATABASE_URL", "presente")

    provider = Mock()
    storage = Mock()
    session_manager = Mock()
    application = Mock()
    memory_repository = Mock()

    with (
        patch.object(main_telegram, "create_provider", return_value=provider),
        patch.object(main_telegram, "SQLiteConversationStorage", return_value=storage),
        patch.object(main_telegram, "SessionManager", return_value=session_manager),
        patch.object(
            main_telegram,
            "MemoryRepository",
            return_value=memory_repository,
        ) as create_repository,
        patch.object(
            main_telegram,
            "create_telegram_application",
            return_value=application,
        ) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_repository.assert_called_once_with()
    assistant = create_application.call_args.kwargs["assistant"]
    assert assistant.memory_repository is memory_repository
    application.run_polling.assert_called_once()
    session_manager.close.assert_called_once()


def test_inicializador_cria_assistente_sem_memory_repository(monkeypatch):
    configure_environment(monkeypatch)
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)

    provider = Mock()
    storage = Mock()
    session_manager = Mock()
    application = Mock()

    with (
        patch.object(main_telegram, "create_provider", return_value=provider),
        patch.object(main_telegram, "SQLiteConversationStorage", return_value=storage),
        patch.object(main_telegram, "SessionManager", return_value=session_manager),
        patch.object(main_telegram, "MemoryRepository") as create_repository,
        patch.object(
            main_telegram,
            "create_telegram_application",
            return_value=application,
        ) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_repository.assert_not_called()
    assistant = create_application.call_args.kwargs["assistant"]
    assert assistant.memory_repository is None
    application.run_polling.assert_called_once()
    session_manager.close.assert_called_once()


def test_inicializador_ignora_memory_database_url_em_branco(monkeypatch):
    configure_environment(monkeypatch)
    monkeypatch.setenv("ELION_MEMORY_DATABASE_URL", "   ")

    provider = Mock()
    storage = Mock()
    session_manager = Mock()
    application = Mock()

    with (
        patch.object(main_telegram, "create_provider", return_value=provider),
        patch.object(main_telegram, "SQLiteConversationStorage", return_value=storage),
        patch.object(main_telegram, "SessionManager", return_value=session_manager),
        patch.object(main_telegram, "MemoryRepository") as create_repository,
        patch.object(
            main_telegram,
            "create_telegram_application",
            return_value=application,
        ) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_repository.assert_not_called()
    assistant = create_application.call_args.kwargs["assistant"]
    assert assistant.memory_repository is None
    application.run_polling.assert_called_once()
    session_manager.close.assert_called_once()
