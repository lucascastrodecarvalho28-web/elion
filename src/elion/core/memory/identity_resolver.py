import re
from collections.abc import Callable
from uuid import UUID

from psycopg import Connection

from elion.core.memory.postgres_client import create_postgres_connection


def resolve_telegram_identity(
    external_id: str,
    connection_factory: Callable[[], Connection] | None = None,
) -> UUID | None:
    """Resolve um ID externo do Telegram para o UUID interno do ELION."""

    if not isinstance(external_id, str):
        raise TypeError("external_id precisa ser uma string.")

    if re.fullmatch(r"[0-9]+", external_id) is None:
        raise ValueError("external_id precisa conter somente dígitos.")

    factory = connection_factory or create_postgres_connection

    with factory() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT elion_private.resolve_telegram_identity(%s)",
                (external_id,),
            )
            row = cursor.fetchone()

    if row is None or row[0] is None:
        return None

    return UUID(str(row[0]))
