import logging

from elion.core.security.logging import (
    SecretRedactionFilter,
    redact_secrets,
)


TELEGRAM_TOKEN = "123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi"


def test_redacts_telegram_token():
    result = redact_secrets(f"Token: {TELEGRAM_TOKEN}")

    assert TELEGRAM_TOKEN not in result
    assert "[REDACTED]" in result


def test_redacts_telegram_token_inside_url():
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getMe"

    result = redact_secrets(url)

    assert TELEGRAM_TOKEN not in result
    assert "/bot[REDACTED]/getMe" in result


def test_redacts_api_keys_and_passwords():
    message = "api_key=secret123 password=senha123 token=abc123"

    result = redact_secrets(message)

    assert "secret123" not in result
    assert "senha123" not in result
    assert "abc123" not in result
    assert result.count("[REDACTED]") == 3


def test_redacts_bearer_authorization():
    result = redact_secrets("Authorization: Bearer abc.def.ghi")

    assert "abc.def.ghi" not in result
    assert "Bearer [REDACTED]" in result


def test_preserves_normal_messages():
    message = "ELION iniciando com Telegram."

    assert redact_secrets(message) == message


def test_filter_redacts_formatted_log_arguments():
    log_filter = SecretRedactionFilter()

    record = logging.LogRecord(
        name="httpx",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="HTTP Request: POST %s",
        args=(f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getMe",),
        exc_info=None,
    )

    assert log_filter.filter(record)

    assert TELEGRAM_TOKEN not in record.getMessage()
    assert "[REDACTED]" in record.getMessage()
    assert record.args == ()


def test_filter_redacts_exception_traceback():
    log_filter = SecretRedactionFilter()

    try:
        raise RuntimeError(f"Falha com token={TELEGRAM_TOKEN}")
    except RuntimeError:
        record = logging.LogRecord(
            name="elion.telegram",
            level=logging.ERROR,
            pathname=__file__,
            lineno=1,
            msg="Erro ao processar requisição",
            args=(),
            exc_info=__import__("sys").exc_info(),
        )

    assert log_filter.filter(record)

    assert TELEGRAM_TOKEN not in record.getMessage()
    assert "[REDACTED]" in record.getMessage()
    assert record.exc_info is None


def test_redacts_basic_authorization_header():
    result = redact_secrets("Authorization: Basic dXNlcjpwYXNzd29yZA==")

    assert "dXNlcjpwYXNzd29yZA==" not in result
    assert "Authorization: Basic [REDACTED]" in result


def test_install_filter_protects_httpx_logs(caplog):
    import logging

    from elion.core.security.logging import install_secret_redaction

    logger = logging.getLogger("httpx")

    with caplog.at_level(logging.INFO, logger="httpx"):
        protected_handlers = install_secret_redaction()

        logger.info(
            "HTTP Request: POST %s",
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getMe",
        )

    assert protected_handlers > 0
    assert TELEGRAM_TOKEN not in caplog.text
    assert "[REDACTED]" in caplog.text
    assert "HTTP Request: POST" in caplog.text


def test_install_filter_is_idempotent():
    from elion.core.security.logging import install_secret_redaction

    root_logger = logging.getLogger()
    handler = logging.StreamHandler()
    root_logger.addHandler(handler)

    try:
        install_secret_redaction()

        first_count = sum(
            isinstance(item, SecretRedactionFilter)
            for item in handler.filters
        )

        install_secret_redaction()

        second_count = sum(
            isinstance(item, SecretRedactionFilter)
            for item in handler.filters
        )

        assert first_count == 1
        assert second_count == 1

    finally:
        root_logger.removeHandler(handler)
        handler.close()


def test_new_handler_receives_sanitized_records(caplog):
    import io

    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    output = io.StringIO()
    handler = logging.StreamHandler(output)
    logger = logging.getLogger("elion.future_handler")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info(
            "Requisição: %s",
            f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/getMe",
        )

        result = output.getvalue()

        assert TELEGRAM_TOKEN not in result
        assert "[REDACTED]" in result

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_redacts_provider_environment_api_keys():
    secrets = [
        "GEMINI_API_KEY=gemini_secret_123",
        "OPENAI_API_KEY=openai_secret_456",
        "DEEPSEEK_API_KEY=deepseek_secret_789",
    ]

    for secret in secrets:
        result = redact_secrets(secret)
        assert secret.split("=", 1)[1] not in result
        assert "[REDACTED]" in result


def test_redacts_api_key_with_environment_variable_colon():
    result = redact_secrets("GEMINI_API_KEY: gemini_secret_123")

    assert "gemini_secret_123" not in result
    assert "[REDACTED]" in result


def test_filter_redacts_custom_extra_fields():
    log_filter = SecretRedactionFilter()

    record = logging.LogRecord(
        name="elion.security",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Requisição processada",
        args=(),
        exc_info=None,
    )

    record.credential = "openai_secret_456"

    assert log_filter.filter(record)
    assert record.credential != "openai_secret_456"
    assert "[REDACTED]" in record.credential


def test_new_handler_redacts_custom_extra_fields():
    import io

    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(
        logging.Formatter("%(message)s | credential=%(credential)s")
    )
    logger = logging.getLogger("elion.future_extra_handler")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info(
            "Requisição processada",
            extra={"credential": "openai_secret_456"},
        )

        result = output.getvalue()

        assert "openai_secret_456" not in result
        assert "[REDACTED]" in result

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_redacts_nested_extra_fields():
    import io

    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    output = io.StringIO()
    handler = logging.StreamHandler(output)
    handler.setFormatter(logging.Formatter("%(context)s"))

    logger = logging.getLogger("elion.nested_extra_security")
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info(
            "Contexto recebido",
            extra={
                "context": {
                    "provider": {
                        "api_key": "nested_secret_123"
                    },
                    "items": [
                        {"credential": "list_secret_456"}
                    ],
                }
            },
        )

        result = output.getvalue()

        assert "nested_secret_123" not in result
        assert "list_secret_456" not in result
        assert "[REDACTED]" in result

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_redacts_circular_extra_fields():
    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    context = {"api_key": "circular_secret_123"}
    context["self"] = context

    logger = logging.getLogger("elion.circular_security")

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            self.record = record

    handler = CaptureHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info("Contexto circular", extra={"context": context})

        assert "circular_secret_123" not in repr(handler.record.context)
        assert "[REDACTED]" in repr(handler.record.context)
        assert "[CIRCULAR]" in repr(handler.record.context)

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_redacts_additional_sensitive_field_names():
    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    logger = logging.getLogger("elion.additional_sensitive_fields")

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            self.record = record

    handler = CaptureHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info(
            "Credenciais recebidas",
            extra={
                "authorization": "Bearer authorization_secret",
                "private_key": "private_secret_123",
                "cookie": "session_cookie_secret",
                "session_id": "session_secret_456",
            },
        )

        result = repr(handler.record.__dict__)

        for secret in (
            "authorization_secret",
            "private_secret_123",
            "session_cookie_secret",
            "session_secret_456",
        ):
            assert secret not in result

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_redacts_custom_object_extra_values():
    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    class SensitiveObject:
        def __str__(self):
            return "custom_object_secret_123"

    logger = logging.getLogger("elion.custom_object_security")

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            self.record = record

    handler = CaptureHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info(
            "Objeto recebido",
            extra={"context": SensitiveObject()},
        )

        assert "custom_object_secret_123" not in str(handler.record.context)

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_preserves_safe_primitive_extra_values():
    from elion.core.security.logging import install_secret_redaction

    install_secret_redaction()

    logger = logging.getLogger("elion.safe_primitive_values")

    class CaptureHandler(logging.Handler):
        def emit(self, record):
            self.record = record

    handler = CaptureHandler()
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)

    try:
        logger.info(
            "Diagnóstico",
            extra={
                "attempts": 3,
                "enabled": True,
                "ratio": 1.5,
                "optional_value": None,
            },
        )

        assert handler.record.attempts == 3
        assert handler.record.enabled is True
        assert handler.record.ratio == 1.5
        assert handler.record.optional_value is None

    finally:
        logger.removeHandler(handler)
        handler.close()


def test_redacts_standalone_provider_keys():
    # Valores inteiramente fictícios apenas para validar os padrões de redação.
    samples = [
        "AIzaFicticioParaTeste000011112222",
        "sk-ficticioParaTeste000011112222",
        "sk-proj-ficticioParaTeste000011112222",
        "sk-ant-ficticioParaTeste000011112222",
    ]

    for fake_key in samples:
        result = redact_secrets(f"Erro ao chamar provedor com {fake_key}.")
        assert fake_key not in result
        assert "[REDACTED]" in result


def test_redacts_postgres_urls_with_credentials():
    for scheme in ("postgres", "postgresql"):
        fake_user = "usuario_ficticio"
        fake_pass = "senha_ficticia_123"
        url = f"{scheme}://{fake_user}:{fake_pass}@db.exemplo.local:5432/elion"

        result = redact_secrets(f"Falha ao conectar em {url}")

        assert fake_user not in result
        assert fake_pass not in result
        assert f"{scheme}://[REDACTED]@db.exemplo.local:5432/elion" in result


def test_preserves_postgres_url_without_credentials():
    message = "Host: postgresql://db.exemplo.local:5432/elion"

    assert redact_secrets(message) == message
