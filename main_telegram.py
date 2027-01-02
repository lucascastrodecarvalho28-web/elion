import logging
import os
import sys

from elion.core.providers.factory import list_providers
from elion.core.security.logging import install_secret_redaction
from elion.core.usage.daily_guard import create_daily_guard_from_env
from elion.interfaces.telegram import (
    create_telegram_application,
    parse_allowed_user_ids,
)
from elion.runtime import shared_runtime


logger = logging.getLogger("elion.telegram")


def telegram_settings():
    token = os.getenv("ELION_TELEGRAM_BOT_TOKEN", "").strip()
    allowed_users = os.getenv("ELION_TELEGRAM_ALLOWED_USERS", "")

    if not token:
        raise ValueError(
            "Configure ELION_TELEGRAM_BOT_TOKEN."
        )

    user_ids = parse_allowed_user_ids(allowed_users)

    return token, user_ids


def iniciar_elion_telegram() -> None:
    """Inicializa o ELION com Telegram e memória persistente."""

    token, user_ids = telegram_settings()
    provider_name = os.getenv("ELION_PROVIDER", "").strip().lower()
    if not provider_name:
        raise ValueError(
            "Configure ELION_PROVIDER: mock, deepseek ou gemini."
        )

    available_providers = list_providers()

    if provider_name not in available_providers:
        raise ValueError(
            f"Provedor inválido: {provider_name}. "
            f"Opções disponíveis: {', '.join(available_providers)}."
        )

    if provider_name == "deepseek" and not os.getenv("DEEPSEEK_MODEL", "").strip():
        raise ValueError(
            "Configure DEEPSEEK_MODEL (por exemplo, deepseek-flash) "
            "antes de usar o provedor deepseek no Telegram."
        )

    daily_guard = None
    if provider_name != "mock":
        daily_guard = create_daily_guard_from_env()

    def log_storage_closed() -> None:
        logger.info("Armazenamento do ELION encerrado.")

    with shared_runtime(
        provider_name,
        on_storage_closed=log_storage_closed,
        daily_guard=daily_guard,
    ) as assistant:
        application = create_telegram_application(
            assistant=assistant,
            token=token,
            allowed_user_ids=user_ids,
        )

        logger.info("ELION iniciando com Telegram.")
        logger.info("Provedor selecionado: %s", provider_name)
        model_name = getattr(assistant.provider, "model_name", None)
        if isinstance(model_name, str):
            logger.info("Modelo em uso: %s", model_name)
        if daily_guard is not None:
            logger.info(
                "Teto diário de IA: %s chamadas, %s tokens; estado: %s",
                daily_guard.max_calls,
                daily_guard.max_tokens,
                daily_guard.state_path,
            )
        logger.info("Memória persistente: SQLite.")

        application.run_polling()


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    install_secret_redaction()

    try:
        iniciar_elion_telegram()
    except (ValueError, RuntimeError) as error:
        logger.error("Não foi possível iniciar o ELION: %s", error)
        sys.exit(1)
    except KeyboardInterrupt:
        logger.info("ELION encerrado pelo usuário.")
