from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from uuid import UUID

from psycopg import Connection

from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import AuthorizationOperation, AuthorizationStatus
from elion.core.memory.postgres_client import create_memory_backend_connection
from elion.core.memory.postgres_context import set_memory_backend_context


class MemoryAuthorizationRepository:
    def __init__(
        self,
        connection_factory: Callable[[], Connection] | None = None,
    ) -> None:
        self.connection_factory = (
            connection_factory or create_memory_backend_connection
        )

    @staticmethod
    def _set_user_context(
        connection: Connection,
        owner_id: UUID,
    ) -> None:
        set_memory_backend_context(connection, owner_id)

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
            target_version_id=row[11] if len(row) > 11 else None,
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
                        expires_at,
                        target_version_id
                    )
                    VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s, %s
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
                        authorization.target_version_id,
                    ),
                )

    @staticmethod
    def _validate_ids(authorization_id, owner_id) -> None:
        if not isinstance(authorization_id, UUID):
            raise TypeError("authorization_id must be a UUID")

        if not isinstance(owner_id, UUID):
            raise TypeError("owner_id must be a UUID")

    @staticmethod
    def _validate_confirmation_reference(confirmation_reference) -> None:
        if (
            not isinstance(confirmation_reference, str)
            or not confirmation_reference.strip()
        ):
            raise ValueError("confirmation_reference não pode ser vazia.")

    def _load_pending(
        self,
        cursor,
        authorization_id: UUID,
        owner_id: UUID,
    ) -> MemoryAuthorization:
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
                expires_at,
                target_version_id
            FROM elion.memory_authorizations
            WHERE authorization_id = %s
              AND owner_id = %s
            """,
            (authorization_id, owner_id),
        )
        row = cursor.fetchone()

        if row is None:
            raise ValueError(
                "Autorização não encontrada para este proprietário."
            )

        authorization = self._from_row(row)

        if authorization.status != AuthorizationStatus.PENDING:
            raise ValueError(
                "A autorização precisa estar pendente para esta transição."
            )

        return authorization

    @staticmethod
    def _ensure_pending_row_updated(cursor) -> None:
        if cursor.rowcount != 1:
            raise ValueError(
                "A autorização pendente não foi encontrada para atualização."
            )

    def grant_authorization(
        self,
        authorization_id: UUID,
        owner_id: UUID,
        confirmation_reference: str,
        *,
        target_version_id: UUID,
    ) -> MemoryAuthorization:
        self._validate_ids(authorization_id, owner_id)
        self._validate_confirmation_reference(confirmation_reference)
        if not isinstance(target_version_id, UUID):
            raise TypeError("target_version_id must be a UUID")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)

            with connection.cursor() as cursor:
                authorization = self._load_pending(
                    cursor, authorization_id, owner_id
                )
                if (
                    authorization.target_version_id is not None
                    and authorization.target_version_id != target_version_id
                ):
                    raise ValueError(
                        "target_version_id diverge da versão já vinculada à autorização."
                    )
                transitioned = replace(
                    authorization,
                    status=AuthorizationStatus.GRANTED,
                    confirmation_reference=confirmation_reference,
                    target_version_id=target_version_id,
                    granted_at=datetime.now(timezone.utc),
                )
                cursor.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = %s,
                        confirmation_reference = %s,
                        target_version_id = %s,
                        granted_at = %s
                    WHERE authorization_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (
                        transitioned.status.value,
                        transitioned.confirmation_reference,
                        transitioned.target_version_id,
                        transitioned.granted_at,
                        authorization_id,
                        owner_id,
                    ),
                )
                self._ensure_pending_row_updated(cursor)

        return transitioned

    def deny_authorization(
        self,
        authorization_id: UUID,
        owner_id: UUID,
        confirmation_reference: str,
    ) -> MemoryAuthorization:
        self._validate_ids(authorization_id, owner_id)
        self._validate_confirmation_reference(confirmation_reference)

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)

            with connection.cursor() as cursor:
                authorization = self._load_pending(
                    cursor, authorization_id, owner_id
                )
                transitioned = replace(
                    authorization,
                    status=AuthorizationStatus.DENIED,
                    confirmation_reference=confirmation_reference,
                    denied_at=datetime.now(timezone.utc),
                )
                cursor.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = %s,
                        confirmation_reference = %s,
                        denied_at = %s
                    WHERE authorization_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (
                        transitioned.status.value,
                        transitioned.confirmation_reference,
                        transitioned.denied_at,
                        authorization_id,
                        owner_id,
                    ),
                )
                self._ensure_pending_row_updated(cursor)

        return transitioned

    def expire_authorization(
        self,
        authorization_id: UUID,
        owner_id: UUID,
        expires_at: datetime | None = None,
    ) -> MemoryAuthorization:
        self._validate_ids(authorization_id, owner_id)

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)

            with connection.cursor() as cursor:
                authorization = self._load_pending(
                    cursor, authorization_id, owner_id
                )
                if expires_at is None:
                    default_expires_at = datetime.now(timezone.utc)
                    if default_expires_at <= authorization.created_at:
                        default_expires_at = (
                            authorization.created_at
                            + timedelta(microseconds=1)
                        )
                    expires_at_value = default_expires_at
                else:
                    expires_at_value = expires_at

                transitioned = replace(
                    authorization,
                    status=AuthorizationStatus.EXPIRED,
                    expires_at=expires_at_value,
                )
                cursor.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = %s,
                        expires_at = %s
                    WHERE authorization_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (
                        transitioned.status.value,
                        transitioned.expires_at,
                        authorization_id,
                        owner_id,
                    ),
                )
                self._ensure_pending_row_updated(cursor)

        return transitioned

    def revoke_authorization(
        self,
        authorization_id: UUID,
        owner_id: UUID,
    ) -> MemoryAuthorization:
        self._validate_ids(authorization_id, owner_id)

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
                        expires_at,
                        target_version_id
                    FROM elion.memory_authorizations
                    WHERE authorization_id = %s
                      AND owner_id = %s
                    FOR UPDATE
                    """,
                    (authorization_id, owner_id),
                )
                row = cursor.fetchone()
                if row is None:
                    raise ValueError(
                        "Autorização não encontrada para este proprietário."
                    )
                authorization = self._from_row(row)
                if authorization.status != AuthorizationStatus.GRANTED:
                    raise ValueError(
                        "A autorização precisa estar concedida para revogação."
                    )
                transitioned = replace(
                    authorization,
                    status=AuthorizationStatus.REVOKED,
                    revoked_at=datetime.now(timezone.utc),
                )
                cursor.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = %s,
                        revoked_at = %s
                    WHERE authorization_id = %s
                      AND owner_id = %s
                      AND status = 'granted'
                    """,
                    (
                        transitioned.status.value,
                        transitioned.revoked_at,
                        authorization_id,
                        owner_id,
                    ),
                )
                if cursor.rowcount != 1:
                    raise ValueError(
                        "A autorização concedida não foi encontrada para revogação."
                    )

        return transitioned

    def get_authorization(
        self,
        authorization_id: UUID,
        owner_id: UUID,
    ) -> MemoryAuthorization | None:
        self._validate_ids(authorization_id, owner_id)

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
                        expires_at,
                        target_version_id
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

    def find_pending_save_authorization(
        self,
        owner_id: UUID,
        resource_id: UUID,
    ) -> MemoryAuthorization | None:
        """Busca a única autorização save pendente do proprietário para o recurso."""
        self._validate_ids(resource_id, owner_id)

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
                        expires_at,
                        target_version_id
                    FROM elion.memory_authorizations
                    WHERE owner_id = %s
                      AND resource_id = %s
                      AND operation = 'save'
                      AND status = 'pending'
                    ORDER BY created_at DESC, authorization_id
                    LIMIT 2
                    """,
                    (owner_id, resource_id),
                )
                rows = cursor.fetchall()

        if not rows:
            return None
        if len(rows) > 1:
            raise ValueError(
                "Há mais de uma autorização pendente para esta memória."
            )

        return self._from_row(rows[0])

    def find_save_authorization_by_status(
        self,
        owner_id: UUID,
        resource_id: UUID,
        status: AuthorizationStatus,
    ) -> MemoryAuthorization | None:
        """Busca a autorização save mais recente do proprietário no status informado."""
        self._validate_ids(resource_id, owner_id)
        if not isinstance(status, AuthorizationStatus):
            raise TypeError("status must be an AuthorizationStatus")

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
                        expires_at,
                        target_version_id
                    FROM elion.memory_authorizations
                    WHERE owner_id = %s
                      AND resource_id = %s
                      AND operation = 'save'
                      AND status = %s
                    ORDER BY created_at DESC, authorization_id
                    LIMIT 1
                    """,
                    (owner_id, resource_id, status.value),
                )
                row = cursor.fetchone()

        if row is None:
            return None
        return self._from_row(row)

    def update_pending_target_version(
        self,
        authorization_id: UUID,
        owner_id: UUID,
        target_version_id: UUID,
    ) -> MemoryAuthorization:
        """Atualiza target_version_id somente enquanto a autorização save está pending."""
        self._validate_ids(authorization_id, owner_id)
        if not isinstance(target_version_id, UUID):
            raise TypeError("target_version_id must be a UUID")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)

            with connection.cursor() as cursor:
                authorization = self._load_pending(
                    cursor, authorization_id, owner_id
                )
                if authorization.operation != AuthorizationOperation.SAVE:
                    raise ValueError(
                        "Apenas autorizações save podem atualizar target_version_id."
                    )
                transitioned = replace(
                    authorization,
                    target_version_id=target_version_id,
                )
                cursor.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET target_version_id = %s
                    WHERE authorization_id = %s
                      AND owner_id = %s
                      AND operation = 'save'
                      AND status = 'pending'
                    """,
                    (
                        target_version_id,
                        authorization_id,
                        owner_id,
                    ),
                )
                self._ensure_pending_row_updated(cursor)

        return transitioned
