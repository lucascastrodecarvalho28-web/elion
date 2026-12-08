from uuid import UUID

from psycopg import Connection


def set_memory_backend_context(
    connection: Connection,
    owner_id: UUID,
) -> None:
    """Configura o papel e o proprietário na transação atual."""

    if not isinstance(owner_id, UUID):
        raise TypeError("owner_id deve ser um UUID.")

    connection.execute("SET LOCAL ROLE elion_backend")

    connection.execute(
        "SELECT set_config('app.current_user_id', %s, true)",
        (str(owner_id),),
    )
