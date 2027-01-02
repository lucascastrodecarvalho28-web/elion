from unittest.mock import Mock, patch

import pytest

import main_telegram
from elion import runtime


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
        patch.object(runtime, "create_provider", return_value=provider) as create_provider,
        patch.object(runtime, "SQLiteConversationStorage", return_value=storage) as create_storage,
        patch.object(runtime, "SessionManager", return_value=session_manager) as create_manager,
        patch.object(main_telegram, "create_telegram_application", return_value=application) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_provider.assert_called_once_with("mock")
    create_storage.assert_called_once_with(":memory:")
    create_manager.assert_called_once_with(storage=storage)
    create_application.assert_called_once()
    kwargs = create_application.call_args.kwargs
    assert kwargs["allowed_user_ids"] == frozenset({123, 456})
    assert kwargs["assistant"].provider is provider
    assert kwargs["assistant"].session_manager is session_manager

    application.run_polling.assert_called_once()
    session_manager.close.assert_called_once()


def test_inicializador_fecha_memoria_se_polling_falhar(monkeypatch):
    configure_environment(monkeypatch)

    storage = Mock()
    session_manager = Mock()
    application = Mock()
    application.run_polling.side_effect = RuntimeError("Falha simulada")

    with (
        patch.object(runtime, "create_provider", return_value=Mock()),
        patch.object(runtime, "SQLiteConversationStorage", return_value=storage),
        patch.object(runtime, "SessionManager", return_value=session_manager),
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
        patch.object(runtime, "create_provider", return_value=provider),
        patch.object(runtime, "SQLiteConversationStorage", return_value=storage),
        patch.object(runtime, "SessionManager", return_value=session_manager),
        patch.object(
            runtime,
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
        patch.object(runtime, "create_provider", return_value=provider),
        patch.object(runtime, "SQLiteConversationStorage", return_value=storage),
        patch.object(runtime, "SessionManager", return_value=session_manager),
        patch.object(runtime, "MemoryRepository") as create_repository,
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
        patch.object(runtime, "create_provider", return_value=provider),
        patch.object(runtime, "SQLiteConversationStorage", return_value=storage),
        patch.object(runtime, "SessionManager", return_value=session_manager),
        patch.object(runtime, "MemoryRepository") as create_repository,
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


def test_inicializador_fecha_memoria_se_criacao_do_telegram_falhar(monkeypatch):
    configure_environment(monkeypatch)
    with (
        patch.object(runtime, "SessionManager") as manager,
        patch.object(
            main_telegram,
            "create_telegram_application",
            side_effect=RuntimeError("Falha ao criar Telegram"),
        ),
        patch.object(runtime, "SQLiteConversationStorage"),
    ):
        with pytest.raises(RuntimeError, match="Falha ao criar Telegram"):
            main_telegram.iniciar_elion_telegram()

    manager.return_value.close.assert_called_once_with()


@pytest.mark.parametrize("fail_close", [False, True])
def test_log_de_encerramento_depende_do_fechamento(monkeypatch, caplog, fail_close):
    configure_environment(monkeypatch)
    caplog.set_level("INFO", logger=main_telegram.logger.name)
    message = "Armazenamento do ELION encerrado."
    failure = RuntimeError("Falha ao fechar o armazenamento")

    def close():
        assert message not in caplog.messages
        if fail_close:
            raise failure

    storage = Mock()
    storage.close.side_effect = close
    with (
        patch.object(runtime, "SQLiteConversationStorage", return_value=storage),
        patch.object(main_telegram, "create_telegram_application"),
    ):
        if fail_close:
            with pytest.raises(RuntimeError) as caught:
                main_telegram.iniciar_elion_telegram()
            assert caught.value is failure
            assert message not in caplog.messages
        else:
            main_telegram.iniciar_elion_telegram()
            assert caplog.messages.count(message) == 1

    storage.close.assert_called_once_with()


def test_configuracao_compartilhada_independe_do_provedor(monkeypatch):
    configure_environment(monkeypatch)
    monkeypatch.delenv("ELION_PROVIDER", raising=False)
    with patch.object(main_telegram, "shared_runtime") as runtime_factory:
        _, users = main_telegram.telegram_settings()
    assert users == frozenset({123, 456})
    runtime_factory.assert_not_called()


@pytest.mark.parametrize("model_value", [None, "", "   "])
def test_inicializador_deepseek_exige_modelo_explicito(
    monkeypatch, model_value
):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "token-teste")
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123")
    monkeypatch.setenv("ELION_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "chave-de-teste")

    if model_value is None:
        monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)
    else:
        monkeypatch.setenv("DEEPSEEK_MODEL", model_value)

    with patch.object(runtime, "create_provider") as create_provider:
        with pytest.raises(ValueError, match="DEEPSEEK_MODEL"):
            main_telegram.iniciar_elion_telegram()

    create_provider.assert_not_called()


def test_inicializador_deepseek_flash_cria_guarda_diaria(monkeypatch):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "token-teste")
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123")
    monkeypatch.setenv("ELION_PROVIDER", "deepseek")
    monkeypatch.setenv("DEEPSEEK_API_KEY", "chave-de-teste")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-flash")
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)
    monkeypatch.delenv("ELION_AI_INPUT_PRICE_PER_MILLION", raising=False)
    monkeypatch.delenv("ELION_AI_OUTPUT_PRICE_PER_MILLION", raising=False)

    provider = Mock()
    provider.provider_id = "deepseek:deepseek-flash"
    provider.provider_name = "deepseek"
    provider.model_name = "deepseek-flash"
    guard = Mock()
    guard.max_calls = 50
    guard.max_tokens = 100_000
    guard.state_path = "data/elion_usage_daily.json"
    storage = Mock()
    session_manager = Mock()
    application = Mock()

    with (
        patch.object(
            runtime,
            "create_provider",
            return_value=provider,
        ) as create_provider,
        patch.object(
            runtime,
            "SQLiteConversationStorage",
            return_value=storage,
        ),
        patch.object(
            runtime,
            "SessionManager",
            return_value=session_manager,
        ),
        patch.object(
            main_telegram,
            "create_daily_guard_from_env",
            return_value=guard,
        ) as create_guard,
        patch.object(
            main_telegram,
            "create_telegram_application",
            return_value=application,
        ) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_guard.assert_called_once_with()
    create_provider.assert_called_once_with("deepseek")
    assistant = create_application.call_args.kwargs["assistant"]
    assert assistant.daily_guard is guard
    assert assistant.provider is provider
    assert assistant.pricing_registry is None
    application.run_polling.assert_called_once()
    session_manager.close.assert_called_once()


def test_inicializador_mock_nao_cria_guarda(monkeypatch):
    configure_environment(monkeypatch)
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)
    monkeypatch.delenv("ELION_AI_INPUT_PRICE_PER_MILLION", raising=False)
    monkeypatch.delenv("ELION_AI_OUTPUT_PRICE_PER_MILLION", raising=False)

    provider = Mock()
    provider.provider_id = "mock:mock-model"
    provider.provider_name = "mock"
    provider.model_name = "mock-model"
    storage = Mock()
    session_manager = Mock()
    application = Mock()

    with (
        patch.object(
            runtime,
            "create_provider",
            return_value=provider,
        ),
        patch.object(
            runtime,
            "SQLiteConversationStorage",
            return_value=storage,
        ),
        patch.object(
            runtime,
            "SessionManager",
            return_value=session_manager,
        ),
        patch.object(
            main_telegram,
            "create_daily_guard_from_env",
        ) as create_guard,
        patch.object(
            main_telegram,
            "create_telegram_application",
            return_value=application,
        ) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_guard.assert_not_called()
    assistant = create_application.call_args.kwargs["assistant"]
    assert assistant.daily_guard is None


def test_inicializador_gemini_cria_guarda(monkeypatch):
    monkeypatch.setenv("ELION_TELEGRAM_BOT_TOKEN", "token-teste")
    monkeypatch.setenv("ELION_TELEGRAM_ALLOWED_USERS", "123")
    monkeypatch.setenv("ELION_PROVIDER", "gemini")
    monkeypatch.setenv("ELION_DATABASE_PATH", ":memory:")
    monkeypatch.delenv("ELION_MEMORY_DATABASE_URL", raising=False)
    monkeypatch.delenv("ELION_AI_INPUT_PRICE_PER_MILLION", raising=False)
    monkeypatch.delenv("ELION_AI_OUTPUT_PRICE_PER_MILLION", raising=False)

    provider = Mock()
    provider.provider_id = "gemini:gemini-3.5-flash"
    provider.provider_name = "gemini"
    provider.model_name = "gemini-3.5-flash"
    guard = Mock()
    guard.max_calls = 50
    guard.max_tokens = 100_000
    guard.state_path = "data/elion_usage_daily.json"
    storage = Mock()
    session_manager = Mock()
    application = Mock()

    with (
        patch.object(
            runtime,
            "create_provider",
            return_value=provider,
        ),
        patch.object(
            runtime,
            "SQLiteConversationStorage",
            return_value=storage,
        ),
        patch.object(
            runtime,
            "SessionManager",
            return_value=session_manager,
        ),
        patch.object(
            main_telegram,
            "create_daily_guard_from_env",
            return_value=guard,
        ) as create_guard,
        patch.object(
            main_telegram,
            "create_telegram_application",
            return_value=application,
        ) as create_application,
    ):
        main_telegram.iniciar_elion_telegram()

    create_guard.assert_called_once_with()
    assistant = create_application.call_args.kwargs["assistant"]
    assert assistant.daily_guard is guard

