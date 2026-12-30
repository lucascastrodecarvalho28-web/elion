"""Proteção de registros de log contra exposição acidental de credenciais."""

import logging
import re
import traceback


_REDACTED = "[REDACTED]"

_PATTERNS = (
    # Token do Telegram isolado.
    re.compile(r"\b\d{8,10}:[A-Za-z0-9_-]{30,}\b"),

    # Token do Telegram dentro do caminho /bot<TOKEN>/.
    re.compile(r"(?i)(/bot)\d{8,10}:[A-Za-z0-9_-]{30,}"),

    # Cabeçalhos Authorization completos, incluindo esquema e credencial.
    re.compile(
        r"(?i)\b(Authorization\s*[:=]\s*)(Bearer|Basic)\s+[^\s&,;]+"
    ),

    # Credenciais em atribuições, como api_key=..., token: ...
    re.compile(
        r"""(?i)\b([a-z0-9_]*(?:api[_-]?key|access[_-]?token|
        refresh[_-]?token|client[_-]?secret|credential|token|
        secret|password|passwd))
        (\s*[:=]\s*)
        (?:"[^"]*"|'[^']*'|[^\s&,;]+)""",
        re.VERBOSE,
    ),

    # Cabeçalhos de autorização HTTP.
    re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"),

    # Chaves de API soltas no formato Google/Gemini.
    re.compile(r"\bAIza[0-9A-Za-z_-]{16,}\b"),

    # Chaves de API soltas no formato sk-... (OpenAI, DeepSeek, Anthropic).
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b"),

    # URLs PostgreSQL com usuário e senha embutidos.
    re.compile(r"(?i)\b(postgres(?:ql)?://)[^:@/\s]+:[^@/\s]+@"),
)


def redact_secrets(value: str) -> str:
    """Substitui credenciais reconhecidas por um marcador seguro."""
    if not isinstance(value, str):
        return value

    value = _PATTERNS[0].sub(_REDACTED, value)
    value = _PATTERNS[1].sub(r"\1" + _REDACTED, value)
    value = _PATTERNS[2].sub(lambda match: match.group(1) + match.group(2) + " " + _REDACTED, value)
    value = _PATTERNS[3].sub(
        lambda match: match.group(1) + match.group(2) + _REDACTED,
        value,
    )
    value = _PATTERNS[4].sub("Bearer " + _REDACTED, value)
    value = _PATTERNS[5].sub(_REDACTED, value)
    value = _PATTERNS[6].sub(_REDACTED, value)
    value = _PATTERNS[7].sub(r"\1" + _REDACTED + "@", value)

    return value


_SENSITIVE_KEY_PATTERN = re.compile(
    r"(?i)(api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"client[_-]?secret|private[_-]?key|authorization|cookie|"
    r"session[_-]?id|credential|token|secret|password|passwd)"
)


def _redact_extra_value(value, active=None, depth=0):
    """Sanitiza recursivamente valores usados em campos extras."""
    if isinstance(value, str):
        return redact_secrets(value)

    if value is None or isinstance(value, (bool, int, float)):
        return value

    if not isinstance(value, (dict, list, tuple, set, frozenset)):
        return "[OBJECT_REDACTED]"

    if depth >= 20:
        return "[MAX_DEPTH]"

    if active is None:
        active = set()

    identity = id(value)
    if identity in active:
        return "[CIRCULAR]"

    active.add(identity)

    try:
        if isinstance(value, dict):
            return {
                key: (
                    _REDACTED
                    if _SENSITIVE_KEY_PATTERN.search(str(key))
                    else _redact_extra_value(item, active, depth + 1)
                )
                for key, item in value.items()
            }

        items = (
            _redact_extra_value(item, active, depth + 1)
            for item in value
        )

        if isinstance(value, list):
            return list(items)
        if isinstance(value, tuple):
            return tuple(items)
        if isinstance(value, set):
            return set(items)
        return frozenset(items)

    finally:
        active.remove(identity)


class SecretRedactionFilter(logging.Filter):
    """Sanitiza mensagens e exceções antes de chegarem aos handlers."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
        except Exception:
            message = "[Mensagem de log não pôde ser formatada]"

        if record.exc_info:
            try:
                exception_text = "".join(
                    traceback.format_exception(*record.exc_info)
                )
                message = f"{message}\n{exception_text}"
            except Exception:
                message = f"{message}\n[Exceção não pôde ser formatada]"

        record.msg = redact_secrets(message)
        record.args = ()

        # Evita que o Formatter acrescente novamente a exceção original.
        record.exc_info = None
        record.exc_text = None

        if record.stack_info:
            record.stack_info = redact_secrets(record.stack_info)

        # Campos extras são incorporados depois da criação do LogRecord.
        standard_fields = {
            "name", "msg", "args", "levelname", "levelno",
            "pathname", "filename", "module", "exc_info",
            "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread",
            "threadName", "processName", "process", "taskName",
        }

        for key, value in list(record.__dict__.items()):
            if key in standard_fields:
                continue

            if _SENSITIVE_KEY_PATTERN.search(str(key)):
                record.__dict__[key] = _REDACTED
            else:
                record.__dict__[key] = _redact_extra_value(value)

        return True


def _install_record_factory() -> None:
    """Sanitiza registros antes de serem distribuídos aos handlers."""
    current_factory = logging.getLogRecordFactory()

    if getattr(current_factory, "_elion_secret_redaction", False):
        return

    previous_factory = current_factory

    def secure_record_factory(*args, **kwargs):
        record = previous_factory(*args, **kwargs)
        _REDACTION_FILTER.filter(record)
        return record

    secure_record_factory._elion_secret_redaction = True
    logging.setLogRecordFactory(secure_record_factory)


def _install_logger_make_record() -> None:
    """Sanitiza registros depois da incorporação dos campos extras."""
    current_method = logging.Logger.makeRecord

    if getattr(current_method, "_elion_secret_redaction", False):
        return

    previous_method = current_method

    def secure_make_record(self, *args, **kwargs):
        record = previous_method(self, *args, **kwargs)
        _REDACTION_FILTER.filter(record)
        return record

    secure_make_record._elion_secret_redaction = True
    logging.Logger.makeRecord = secure_make_record


_REDACTION_FILTER = SecretRedactionFilter()


def install_secret_redaction() -> int:
    """Instala o filtro nos handlers existentes e retorna quantos foram protegidos."""
    _install_record_factory()
    _install_logger_make_record()
    redaction_filter = SecretRedactionFilter()
    handlers = []

    root_logger = logging.getLogger()
    handlers.extend(root_logger.handlers)

    # Alguns loggers podem possuir handlers próprios, sem propagação.
    for logger in logging.root.manager.loggerDict.values():
        if isinstance(logger, logging.Logger):
            handlers.extend(logger.handlers)

    protected_handlers = set()

    for handler in handlers:
        if handler in protected_handlers:
            continue

        protected_handlers.add(handler)

        if not any(
            isinstance(item, SecretRedactionFilter)
            for item in handler.filters
        ):
            handler.addFilter(redaction_filter)

    return len(protected_handlers)
