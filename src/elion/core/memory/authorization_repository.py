from collections.abc import Callable
from uuid import UUID

from psycopg import Connection

from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import AuthorizationOperation, AuthorizationStatus
from elion.core.memory.postgres_client import create_postgres_connection


class MemoryAuthorizationRepository:
    def __init__(
        self,
        connection_factory: Callable[[], Connection] | None = None,
    ) -> None:
        self.connection_factory = (
            connection_factory or create_postgres_connection
        )

    @staticmethod
    def _set_user_context(
        connection: Connection,
        owner_id: UUID,
    ) -> None:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT set_config('app.current_user_id', %s, true)",
                (str(owner_id),),
            )

    @staticmethod
    def _from_row(row: tuple) -> MemoryAuthorization:
        return MemoryAuthorization(
            owner_id=row[0],
            resource_id=row[1],
            operation=AuthorizationOperation(row[2]),
            authorization_id=row[3],
            status=AuthorizationStatus(row[4]),
            confirmation_reference=row[5],
            created_at=row[6],
            granted_at=row[7],
            denied_at=row[8],
            revoked_at=row[9],
            expires_at=row[10],
        )

    def save_authorization(
        self,
        authorization: MemoryAuthorization,
    ) -> None:
        if not isinstance(authorization, MemoryAuthorization):
            raise TypeError("authorization must be a MemoryAuthorization")

        if authorization.status != AuthorizationStatus.PENDING:
            raise ValueError("Only pending authorizations can be created")

        with self.connection_factory() as connection:
            self._set_user_context(connection, authorization.owner_id)

            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO elion.memory_authorizations (
                        authorization_id,
                        owner_id,
                        resource_id,
                        operation,
                        status,
                        confirmation_reference,
                        created_at,
                        granted_at,
                        denied_at,
                        revoked_at,
                        expires_at
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        authorization.authorization_id,
                        authorization.owner_id,
                        authorization.resource_id,
                        authorization.operation.value,
                        authorization.status.value,
                        authorization.confirmation_reference,
                        authorization.created_at,
                        authorization.granted_at,
                        authorization.denied_at,
                        authorization.revoked_at,
                        authorization.expires_at,
                    ),
                )

    def get_authorization(
        self,
        authorization_id: UUID,
        owner_id: UUID,
    ) -> MemoryAuthorization | None:
        if not isinstance(authorization_id, UUID):
            raise TypeError("authorization_id must be a UUID")

        if not isinstance(owner_id, UUID):
            raise TypeError("owner_id must be a UUID")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)

            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        owner_id,
                        resource_id,
                        operation,
                        authorization_id,
                        status,
                        confirmation_reference,
                        created_at,
                        granted_at,
                        denied_at,
                        revoked_at,
                        expires_at
                    FROM elion.memory_authorizations
                    WHERE authorization_id = %s
                      AND owner_id = %s
                    """,
                    (authorization_id, owner_id),
                )
                row = cursor.fetchone()

        if row is None:
            return None

        return self._from_row(row)
