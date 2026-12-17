import logging
import os
import sys

from elion.core.assistant import ElionAssistant
from elion.core.conversation.config import get_database_path
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.memory.repository import MemoryRepository
from elion.core.providers.factory import create_provider, list_providers
from elion.core.security.logging import install_secret_redaction
from elion.interfaces.telegram import (
    create_telegram_application,
    parse_allowed_user_ids,
)


logger = logging.getLogger("elion.telegram")


def iniciar_elion_telegram() -> None:
    """Inicializa o ELION com Telegram e memória persistente."""

    token = os.getenv("ELION_TELEGRAM_BOT_TOKEN", "").strip()
    allowed_users = os.getenv("ELION_TELEGRAM_ALLOWED_USERS", "")
    provider_name = os.getenv("ELION_PROVIDER", "").strip().lower()

    if not token:
        raise ValueError(
            "Configure ELION_TELEGRAM_BOT_TOKEN."
        )

    user_ids = parse_allowed_user_ids(allowed_users)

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

    provider = create_provider(provider_name)

    storage = SQLiteConversationStorage(get_database_path())
    session_manager = SessionManager(storage=storage)

    memory_repository = None
    if os.getenv("ELION_MEMORY_DATABASE_URL", "").strip():
        memory_repository = MemoryRepository()

    assistant = ElionAssistant(
        provider=provider,
        session_manager=session_manager,
        memory_repository=memory_repository,
    )

    try:
        application = create_telegram_application(
            assistant=assistant,
            token=token,
            allowed_user_ids=user_ids,
        )

        logger.info("ELION iniciando com Telegram.")
        logger.info("Provedor selecionado: %s", provider_name)
        logger.info("Memória persistente: SQLite.")

        application.run_polling()

    finally:
        session_manager.close()
        logger.info("Armazenamento do ELION encerrado.")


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
