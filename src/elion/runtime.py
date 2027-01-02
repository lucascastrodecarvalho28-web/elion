"""Montagem e ciclo de vida do núcleo compartilhado pelas interfaces."""

import logging
import os
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from elion.core.assistant import ElionAssistant
from elion.core.conversation.config import get_database_path
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.memory.repository import MemoryRepository
from elion.core.providers.factory import create_provider
from elion.core.usage.pricing_registry import create_env_pricing_registry


@contextmanager
def shared_runtime(
    provider_name: str,
    *,
    on_storage_closed: Callable[[], None] | None = None,
    daily_guard=None,
) -> Iterator[ElionAssistant]:
    """Abra uma vez por processo e injete o mesmo assistente nas interfaces."""
    provider = create_provider(provider_name)
    pricing_registry = (
        create_env_pricing_registry(provider.provider_id)
        if provider_name.strip().lower() != "mock"
        else None
    )
    storage = SQLiteConversationStorage(get_database_path())
    resource = storage
    failed = True
    try:
        manager = SessionManager(storage=storage)
        resource = manager
        repository = None
        if os.getenv("ELION_MEMORY_DATABASE_URL", "").strip():
            repository = MemoryRepository()

        yield ElionAssistant(
            provider=provider,
            session_manager=manager,
            memory_repository=repository,
            daily_guard=daily_guard,
            pricing_registry=pricing_registry,
        )
        failed = False
    finally:
        try:
            resource.close()
            if on_storage_closed is not None:
                on_storage_closed()
        except Exception as exc:
            if not failed:
                raise
            logging.getLogger(__name__).error(
                "Falha secundária ao encerrar o runtime (%s).", type(exc).__name__
            )
