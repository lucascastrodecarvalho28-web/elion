from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from uuid import UUID

from psycopg import Connection

from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    SensitivityLevel,
    SourceType,
)
from elion.core.memory.models import Memory
from elion.core.memory.postgres_client import create_memory_backend_connection
from elion.core.memory.postgres_context import set_memory_backend_context
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion


class MemoryRepository:
    """Persiste memórias, versões e fontes no PostgreSQL."""

    def __init__(
        self,
        connection_factory: Callable[[], Connection] | None = None,
    ):
        self.connection_factory = (
            connection_factory or create_memory_backend_connection
        )

    @staticmethod
    def _validate_uuid(value, field_name: str) -> None:
        """Valida se um identificador informado é um UUID."""
        if not isinstance(value, UUID):
            raise TypeError(f"{field_name} precisa ser um UUID.")

    @staticmethod
    def _set_user_context(connection: Connection, owner_id) -> None:
        """Define o proprietário da operação na transação atual."""
        set_memory_backend_context(connection, owner_id)

    def save_memory(
        self,
        memory: Memory,
        version: MemoryVersion,
        sources: Sequence[MemorySource] = (),
    ) -> None:
        """Salva uma memória completa em uma única transação."""

        if not isinstance(memory, Memory):
            raise TypeError("memory precisa ser Memory.")

        if memory.status != MemoryStatus.PENDING:
            raise ValueError(
                "A memória nova precisa ter status pending."
            )

        if memory.sensitivity == SensitivityLevel.CREDENTIALS:
            raise ValueError(
                "A memória nova não pode ter sensibilidade credentials."
            )

        if not isinstance(version, MemoryVersion):
            raise TypeError("version precisa ser MemoryVersion.")

        if memory.memory_id != version.memory_id:
            raise ValueError(
                "A versão precisa pertencer à memória informada."
            )

        if memory.current_version_id != version.version_id:
            raise ValueError(
                "A versão informada precisa ser a versão atual da memória."
            )

        if memory.owner_id is None:
            raise ValueError("A memória precisa possuir um proprietário.")

        if not isinstance(sources, (list, tuple)):
            raise TypeError("sources precisa ser uma lista ou tupla.")

        sources = tuple(sources)

        if any(not isinstance(source, MemorySource) for source in sources):
            raise TypeError("Todas as fontes precisam ser MemorySource.")

        source_ids = [source.source_id for source in sources]

        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Não é permitido repetir fontes.")

        if set(source_ids) != set(version.source_ids):
            raise ValueError(
                "As fontes informadas precisam corresponder às fontes da versão."
            )

        for source in sources:
            if source.owner_id != memory.owner_id:
                raise ValueError(
                    "A fonte precisa pertencer ao mesmo proprietário da memória."
                )

        with self.connection_factory() as connection:
            self._set_user_context(connection, memory.owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO elion.memories (
                        memory_id,
                        owner_id,
                        category,
                        nature,
                        sensitivity,
                        status,
                        current_version_id,
                        created_at,
                        updated_at,
                        valid_from,
                        valid_until
                    ) VALUES (
                        %s, %s, %s, %s, %s, %s,
                        %s, %s, %s, %s, %s
                    )
                    """,
                    (
                        memory.memory_id,
                        memory.owner_id,
                        memory.category.value,
                        memory.nature.value,
                        memory.sensitivity.value,
                        memory.status.value,
                        memory.current_version_id,
                        memory.created_at,
                        memory.updated_at,
                        memory.valid_from,
                        memory.valid_until,
                    ),
                )

                cursor.execute(
                    """
                    INSERT INTO elion.memory_versions (
                        version_id,
                        memory_id,
                        owner_id,
                        version_number,
                        content,
                        confidence,
                        previous_version_id,
                        created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        version.version_id,
                        version.memory_id,
                        memory.owner_id,
                        version.version_number,
                        version.content,
                        version.confidence,
                        version.previous_version_id,
                        version.created_at,
                    ),
                )

                for source in sources:
                    cursor.execute(
                        """
                        INSERT INTO elion.memory_sources (
                            source_id,
                            owner_id,
                            source_type,
                            source_reference,
                            description,
                            created_at
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        """,
                        (
                            source.source_id,
                            source.owner_id,
                            source.source_type.value,
                            source.source_reference,
                            source.description,
                            source.created_at,
                        ),
                    )

                    cursor.execute(
                        """
                        INSERT INTO elion.memory_version_sources (
                            owner_id,
                            memory_id,
                            version_id,
                            source_id
                        ) VALUES (%s, %s, %s, %s)
                        """,
                        (
                            memory.owner_id,
                            memory.memory_id,
                            version.version_id,
                            source.source_id,
                        ),
                    )

    @staticmethod
    def _lock_memory_and_authorization(
        cursor,
        memory_id,
        owner_id,
        authorization_id,
    ):
        """Trava as linhas da memória e da autorização na transação."""
        cursor.execute(
            """
            SELECT memory_id, owner_id, status, current_version_id
            FROM elion.memories
            WHERE memory_id = %s
              AND owner_id = %s
            FOR UPDATE
            """,
            (memory_id, owner_id),
        )
        memory_row = cursor.fetchone()

        if memory_row is None or memory_row[1] != owner_id:
            raise ValueError(
                "Memória não encontrada para este proprietário."
            )

        cursor.execute(
            """
            SELECT
                authorization_id,
                owner_id,
                resource_id,
                operation,
                status,
                confirmation_reference,
                expires_at,
                target_version_id
            FROM elion.memory_authorizations
            WHERE authorization_id = %s
              AND owner_id = %s
            FOR UPDATE
            """,
            (authorization_id, owner_id),
        )
        authorization_row = cursor.fetchone()

        if (
            authorization_row is None
            or authorization_row[1] != owner_id
        ):
            raise ValueError(
                "Autorização não encontrada para este proprietário."
            )

        return memory_row, authorization_row

    @staticmethod
    def _ensure_memory_pending(memory_row) -> None:
        if MemoryStatus(memory_row[2]) != MemoryStatus.PENDING:
            raise ValueError(
                "A memória precisa estar pendente para esta transição."
            )

    @staticmethod
    def _ensure_authorization_targets_memory(
        authorization_row,
        memory_id,
    ) -> None:
        if authorization_row[2] != memory_id:
            raise ValueError(
                "A autorização precisa pertencer à memória informada."
            )

        if (
            AuthorizationOperation(authorization_row[3])
            != AuthorizationOperation.SAVE
        ):
            raise ValueError(
                "A autorização precisa ser da operação save."
            )

    @staticmethod
    def _ensure_memory_row_updated(cursor) -> None:
        if cursor.rowcount != 1:
            raise ValueError(
                "A memória pendente não foi encontrada para atualização."
            )

    def activate_memory(
        self,
        memory_id,
        owner_id,
        authorization_id,
        *,
        valid_until: datetime | None = None,
    ) -> None:
        """Ativa uma memória pendente somente com autorização concedida."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")
        self._validate_uuid(authorization_id, "authorization_id")
        if valid_until is not None:
            if not isinstance(valid_until, datetime):
                raise TypeError("valid_until precisa ser um datetime.")
            if valid_until.tzinfo is None or valid_until.utcoffset() is None:
                raise ValueError("valid_until precisa possuir fuso horário.")
            if valid_until <= datetime.now(timezone.utc):
                raise ValueError("valid_until precisa estar no futuro.")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                memory_row, authorization_row = (
                    self._lock_memory_and_authorization(
                        cursor,
                        memory_id,
                        owner_id,
                        authorization_id,
                    )
                )
                self._ensure_memory_pending(memory_row)
                self._ensure_authorization_targets_memory(
                    authorization_row,
                    memory_id,
                )

                if (
                    AuthorizationStatus(authorization_row[4])
                    != AuthorizationStatus.GRANTED
                ):
                    raise ValueError(
                        "A memória só pode ser ativada com autorização "
                        "concedida."
                    )

                reference = authorization_row[5]
                if not isinstance(reference, str) or not reference.strip():
                    raise ValueError(
                        "A autorização concedida precisa de referência "
                        "de confirmação."
                    )

                expires_at = authorization_row[6]
                if (
                    expires_at is not None
                    and expires_at <= datetime.now(timezone.utc)
                ):
                    raise ValueError(
                        "A autorização concedida está expirada."
                    )

                current_version_id = memory_row[3]
                target_version_id = authorization_row[7]
                if target_version_id is None:
                    raise ValueError(
                        "A autorização concedida precisa estar vinculada "
                        "à versão atual da memória."
                    )
                if target_version_id != current_version_id:
                    raise ValueError(
                        "A versão autorizada diverge da versão atual da memória."
                    )

                if valid_until is None:
                    cursor.execute(
                        """
                        UPDATE elion.memories
                        SET status = %s,
                            updated_at = now()
                        WHERE memory_id = %s
                          AND owner_id = %s
                          AND status = 'pending'
                        """,
                        (MemoryStatus.ACTIVE.value, memory_id, owner_id),
                    )
                else:
                    cursor.execute(
                        """
                        UPDATE elion.memories
                        SET status = %s,
                            valid_until = %s,
                            updated_at = now()
                        WHERE memory_id = %s
                          AND owner_id = %s
                          AND status = 'pending'
                        """,
                        (
                            MemoryStatus.ACTIVE.value,
                            valid_until,
                            memory_id,
                            owner_id,
                        ),
                    )
                self._ensure_memory_row_updated(cursor)

    def archive_memory(
        self,
        memory_id,
        owner_id,
        authorization_id,
    ) -> None:
        """Arquiva uma memória pendente com autorização recusada."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")
        self._validate_uuid(authorization_id, "authorization_id")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                memory_row, authorization_row = (
                    self._lock_memory_and_authorization(
                        cursor,
                        memory_id,
                        owner_id,
                        authorization_id,
                    )
                )
                self._ensure_memory_pending(memory_row)
                self._ensure_authorization_targets_memory(
                    authorization_row,
                    memory_id,
                )

                if (
                    AuthorizationStatus(authorization_row[4])
                    != AuthorizationStatus.DENIED
                ):
                    raise ValueError(
                        "A memória só pode ser arquivada com autorização "
                        "recusada."
                    )

                cursor.execute(
                    """
                    UPDATE elion.memories
                    SET status = %s,
                        updated_at = now()
                    WHERE memory_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (MemoryStatus.ARCHIVED.value, memory_id, owner_id),
                )
                self._ensure_memory_row_updated(cursor)

    def archive_revoked_pending_memory(
        self,
        memory_id,
        owner_id,
        authorization_id,
    ) -> None:
        """Arquiva uma memória pendente cuja autorização save foi revogada."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")
        self._validate_uuid(authorization_id, "authorization_id")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                memory_row, authorization_row = (
                    self._lock_memory_and_authorization(
                        cursor,
                        memory_id,
                        owner_id,
                        authorization_id,
                    )
                )
                self._ensure_memory_pending(memory_row)
                self._ensure_authorization_targets_memory(
                    authorization_row,
                    memory_id,
                )

                if (
                    AuthorizationStatus(authorization_row[4])
                    != AuthorizationStatus.REVOKED
                ):
                    raise ValueError(
                        "A memória só pode ser arquivada por compensação com "
                        "autorização revogada."
                    )

                cursor.execute(
                    """
                    UPDATE elion.memories
                    SET status = %s,
                        updated_at = now()
                    WHERE memory_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (MemoryStatus.ARCHIVED.value, memory_id, owner_id),
                )
                self._ensure_memory_row_updated(cursor)

    def expire_memory(
        self,
        memory_id,
        owner_id,
        authorization_id,
    ) -> None:
        """Expira uma memória pendente com autorização expirada."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")
        self._validate_uuid(authorization_id, "authorization_id")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                memory_row, authorization_row = (
                    self._lock_memory_and_authorization(
                        cursor,
                        memory_id,
                        owner_id,
                        authorization_id,
                    )
                )
                self._ensure_memory_pending(memory_row)
                self._ensure_authorization_targets_memory(
                    authorization_row,
                    memory_id,
                )

                if (
                    AuthorizationStatus(authorization_row[4])
                    != AuthorizationStatus.EXPIRED
                ):
                    raise ValueError(
                        "A memória só pode expirar com autorização expirada."
                    )

                cursor.execute(
                    """
                    UPDATE elion.memories
                    SET status = %s,
                        updated_at = now()
                    WHERE memory_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (MemoryStatus.EXPIRED.value, memory_id, owner_id),
                )
                self._ensure_memory_row_updated(cursor)

    def revoke_memory(
        self,
        memory_id,
        owner_id,
        confirmation_reference: str,
    ) -> None:
        """Desativa memória ativa (active -> archived) e revoga autorizações save/granted."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")
        if (
            not isinstance(confirmation_reference, str)
            or not confirmation_reference.strip()
        ):
            raise ValueError(
                "confirmation_reference não pode ser vazia."
            )

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT memory_id, owner_id, status
                    FROM elion.memories
                    WHERE memory_id = %s
                      AND owner_id = %s
                    FOR UPDATE
                    """,
                    (memory_id, owner_id),
                )
                memory_row = cursor.fetchone()
                if memory_row is None or memory_row[1] != owner_id:
                    raise ValueError(
                        "Memória não encontrada para este proprietário."
                    )
                if MemoryStatus(memory_row[2]) != MemoryStatus.ACTIVE:
                    raise ValueError(
                        "A memória precisa estar ativa para revogação."
                    )

                cursor.execute(
                    """
                    UPDATE elion.memories
                    SET status = %s,
                        updated_at = now()
                    WHERE memory_id = %s
                      AND owner_id = %s
                      AND status = 'active'
                    """,
                    (MemoryStatus.ARCHIVED.value, memory_id, owner_id),
                )
                if cursor.rowcount != 1:
                    raise ValueError(
                        "A memória ativa não foi encontrada para revogação."
                    )

                cursor.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = %s,
                        revocation_confirmation_reference = %s,
                        revoked_at = now()
                    WHERE owner_id = %s
                      AND resource_id = %s
                      AND operation = 'save'
                      AND status = 'granted'
                    """,
                    (
                        AuthorizationStatus.REVOKED.value,
                        confirmation_reference,
                        owner_id,
                        memory_id,
                    ),
                )

    def get_memory(self, memory_id, owner_id):
        """Recupera uma memória, sua versão atual e suas fontes."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")

        from elion.core.memory.enums import (
            InformationNature,
            MemoryCategory,
            MemoryStatus,
            SensitivityLevel,
            SourceType,
        )

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        memory_id, owner_id, category, nature,
                        sensitivity, status, current_version_id,
                        created_at, updated_at, valid_from, valid_until
                    FROM elion.memories
                    WHERE memory_id = %s AND owner_id = %s
                    """,
                    (memory_id, owner_id),
                )
                memory_row = cursor.fetchone()

                if memory_row is None:
                    return None

                cursor.execute(
                    """
                    SELECT
                        version_id, memory_id, version_number,
                        content, confidence, previous_version_id,
                        created_at
                    FROM elion.memory_versions
                    WHERE memory_id = %s AND version_id = %s
                    """,
                    (memory_id, memory_row[6]),
                )
                version_row = cursor.fetchone()

                if version_row is None:
                    raise ValueError("Versão atual não encontrada.")

                cursor.execute(
                    """
                    SELECT
                        s.source_id, s.owner_id, s.source_type,
                        s.source_reference, s.created_at, s.description
                    FROM elion.memory_version_sources vs
                    JOIN elion.memory_sources s
                      ON s.source_id = vs.source_id
                     AND s.owner_id = vs.owner_id
                    WHERE vs.memory_id = %s
                      AND vs.version_id = %s
                      AND vs.owner_id = %s
                    ORDER BY s.created_at, s.source_id
                    """,
                    (memory_id, memory_row[6], owner_id),
                )
                source_rows = cursor.fetchall()

        memory = Memory(
            memory_id=memory_row[0],
            owner_id=memory_row[1],
            category=MemoryCategory(memory_row[2]),
            nature=InformationNature(memory_row[3]),
            sensitivity=SensitivityLevel(memory_row[4]),
            status=MemoryStatus(memory_row[5]),
            current_version_id=memory_row[6],
            created_at=memory_row[7],
            updated_at=memory_row[8],
            valid_from=memory_row[9],
            valid_until=memory_row[10],
        )

        version = MemoryVersion(
            version_id=version_row[0],
            memory_id=version_row[1],
            version_number=version_row[2],
            content=version_row[3],
            confidence=version_row[4],
            previous_version_id=version_row[5],
            created_at=version_row[6],
            source_ids=tuple(row[0] for row in source_rows),
        )

        sources = tuple(
            MemorySource(
                source_id=row[0],
                owner_id=row[1],
                source_type=SourceType(row[2]),
                source_reference=row[3],
                created_at=row[4],
                description=row[5],
            )
            for row in source_rows
        )

        return memory, version, sources

    def list_active_memories(self, owner_id):
        """Lista memórias ativas e válidas do proprietário."""
        self._validate_uuid(owner_id, "owner_id")

        from elion.core.memory.enums import (
            InformationNature,
            MemoryCategory,
            MemoryStatus,
            SensitivityLevel,
        )

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        m.memory_id, m.owner_id, m.category, m.nature,
                        m.sensitivity, m.status, m.current_version_id,
                        m.created_at, m.updated_at, m.valid_from,
                        m.valid_until,
                        v.version_id, v.memory_id, v.version_number,
                        v.content, v.confidence, v.previous_version_id,
                        v.created_at,
                        vs.source_id
                    FROM elion.memories m
                    JOIN elion.memory_versions v
                      ON v.version_id = m.current_version_id
                     AND v.memory_id = m.memory_id
                     AND v.owner_id = m.owner_id
                    LEFT JOIN elion.memory_version_sources vs
                      ON vs.memory_id = m.memory_id
                     AND vs.version_id = v.version_id
                     AND vs.owner_id = m.owner_id
                    WHERE m.owner_id = %s
                      AND m.status = 'active'
                      AND m.sensitivity <> 'credentials'
                      AND (m.valid_from IS NULL OR m.valid_from <= now())
                      AND (m.valid_until IS NULL OR m.valid_until > now())
                    ORDER BY m.updated_at DESC, m.memory_id, vs.source_id
                    """,
                    (owner_id,),
                )
                rows = cursor.fetchall()

        grouped = {}
        for row in rows:
            memory_id = row[0]
            if memory_id not in grouped:
                grouped[memory_id] = {
                    "memory": Memory(
                        memory_id=row[0],
                        owner_id=row[1],
                        category=MemoryCategory(row[2]),
                        nature=InformationNature(row[3]),
                        sensitivity=SensitivityLevel(row[4]),
                        status=MemoryStatus(row[5]),
                        current_version_id=row[6],
                        created_at=row[7],
                        updated_at=row[8],
                        valid_from=row[9],
                        valid_until=row[10],
                    ),
                    "version": row[11:18],
                    "source_ids": [],
                }
            if row[18] is not None:
                grouped[memory_id]["source_ids"].append(row[18])

        return [
            (
                data["memory"],
                MemoryVersion(
                    version_id=data["version"][0],
                    memory_id=data["version"][1],
                    version_number=data["version"][2],
                    content=data["version"][3],
                    confidence=data["version"][4],
                    previous_version_id=data["version"][5],
                    created_at=data["version"][6],
                    source_ids=tuple(data["source_ids"]),
                ),
            )
            for data in grouped.values()
        ]

    def list_memories_with_sources(
        self,
        owner_id,
        *,
        statuses: tuple[MemoryStatus, ...] = (
            MemoryStatus.ACTIVE,
            MemoryStatus.PENDING,
        ),
        include_expired_active: bool = False,
    ) -> list[tuple[Memory, MemoryVersion, tuple[MemorySource, ...]]]:
        """Lista memórias com fontes. Por padrão filtra validade das ativas, preservando pendências."""
        self._validate_uuid(owner_id, "owner_id")
        if not isinstance(statuses, (tuple, list)) or not statuses:
            raise ValueError("statuses precisa conter ao menos um MemoryStatus.")
        status_values = []
        for status in statuses:
            if not isinstance(status, MemoryStatus):
                raise TypeError("Cada status precisa ser MemoryStatus.")
            status_values.append(status.value)

        validity_clause = (
            ""
            if include_expired_active
            else """
                      AND (
                          m.status <> 'active' OR (
                              (m.valid_from IS NULL OR m.valid_from <= now())
                              AND (m.valid_until IS NULL OR m.valid_until > now())
                          )
                      )"""
        )

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    f"""
                    SELECT
                        m.memory_id, m.owner_id, m.category, m.nature,
                        m.sensitivity, m.status, m.current_version_id,
                        m.created_at, m.updated_at, m.valid_from,
                        m.valid_until,
                        v.version_id, v.memory_id, v.version_number,
                        v.content, v.confidence, v.previous_version_id,
                        v.created_at,
                        s.source_id, s.owner_id, s.source_type,
                        s.source_reference, s.description, s.created_at
                    FROM elion.memories m
                    JOIN elion.memory_versions v
                      ON v.version_id = m.current_version_id
                     AND v.memory_id = m.memory_id
                     AND v.owner_id = m.owner_id
                    LEFT JOIN elion.memory_version_sources vs
                      ON vs.memory_id = m.memory_id
                     AND vs.version_id = v.version_id
                     AND vs.owner_id = m.owner_id
                    LEFT JOIN elion.memory_sources s
                      ON s.source_id = vs.source_id
                     AND s.owner_id = m.owner_id
                    WHERE m.owner_id = %s
                      AND m.status = ANY(%s){validity_clause}
                      AND m.sensitivity <> 'credentials'
                    ORDER BY m.updated_at DESC, m.memory_id, s.source_id
                    """,
                    (owner_id, status_values),
                )
                rows = cursor.fetchall()

        grouped = {}
        for row in rows:
            memory_id = row[0]
            if memory_id not in grouped:
                grouped[memory_id] = {
                    "memory": Memory(
                        memory_id=row[0],
                        owner_id=row[1],
                        category=MemoryCategory(row[2]),
                        nature=InformationNature(row[3]),
                        sensitivity=SensitivityLevel(row[4]),
                        status=MemoryStatus(row[5]),
                        current_version_id=row[6],
                        created_at=row[7],
                        updated_at=row[8],
                        valid_from=row[9],
                        valid_until=row[10],
                    ),
                    "version": row[11:18],
                    "sources": [],
                }
            if row[18] is not None:
                grouped[memory_id]["sources"].append(
                    MemorySource(
                        source_id=row[18],
                        owner_id=row[19],
                        source_type=SourceType(row[20]),
                        source_reference=row[21],
                        description=row[22],
                        created_at=row[23],
                    )
                )

        return [
            (
                data["memory"],
                MemoryVersion(
                    version_id=data["version"][0],
                    memory_id=data["version"][1],
                    version_number=data["version"][2],
                    content=data["version"][3],
                    confidence=data["version"][4],
                    previous_version_id=data["version"][5],
                    created_at=data["version"][6],
                    source_ids=tuple(source.source_id for source in data["sources"]),
                ),
                tuple(data["sources"]),
            )
            for data in grouped.values()
        ]

    def add_version(
        self,
        memory_id,
        owner_id,
        version: MemoryVersion,
        sources: Sequence[MemorySource] = (),
    ) -> None:
        """Adiciona uma versão preservando o histórico da memória."""

        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")

        if not isinstance(version, MemoryVersion):
            raise TypeError("version precisa ser MemoryVersion.")

        if version.memory_id != memory_id:
            raise ValueError("A versão precisa pertencer à memória informada.")

        if not isinstance(sources, (list, tuple)):
            raise TypeError("sources precisa ser uma lista ou tupla.")

        sources = tuple(sources)

        if any(not isinstance(source, MemorySource) for source in sources):
            raise TypeError("Todas as fontes precisam ser MemorySource.")

        source_ids = [source.source_id for source in sources]

        if len(source_ids) != len(set(source_ids)):
            raise ValueError("Não é permitido repetir fontes.")

        if set(source_ids) != set(version.source_ids):
            raise ValueError(
                "As fontes informadas precisam corresponder às fontes da versão."
            )

        if any(source.owner_id != owner_id for source in sources):
            raise ValueError(
                "A fonte precisa pertencer ao mesmo proprietário da memória."
            )

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT current_version_id, status
                    FROM elion.memories
                    WHERE memory_id = %s AND owner_id = %s
                    FOR UPDATE
                    """,
                    (memory_id, owner_id),
                )
                memory_row = cursor.fetchone()

                if memory_row is None:
                    raise ValueError("Memória não encontrada para este proprietário.")

                current_version_id, status = memory_row

                if MemoryStatus(status) != MemoryStatus.PENDING:
                    raise ValueError(
                        "A memória precisa estar pendente para receber uma nova versão."
                    )

                if version.previous_version_id != current_version_id:
                    raise ValueError(
                        "A versão anterior precisa ser a versão atual da memória."
                    )

                cursor.execute(
                    """
                    SELECT version_number
                    FROM elion.memory_versions
                    WHERE memory_id = %s AND version_id = %s
                    """,
                    (memory_id, current_version_id),
                )
                current_row = cursor.fetchone()

                if current_row is None:
                    raise ValueError("Versão atual não encontrada.")

                if version.version_number != current_row[0] + 1:
                    raise ValueError("O número da nova versão está incorreto.")

                cursor.execute(
                    """
                    INSERT INTO elion.memory_versions (
                        version_id, memory_id, owner_id, version_number,
                        content, confidence, previous_version_id, created_at
                    ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        version.version_id,
                        version.memory_id,
                        owner_id,
                        version.version_number,
                        version.content,
                        version.confidence,
                        version.previous_version_id,
                        version.created_at,
                    ),
                )

                for source in sources:
                    cursor.execute(
                        """
                        INSERT INTO elion.memory_sources (
                            source_id, owner_id, source_type,
                            source_reference, description, created_at
                        ) VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (source_id) DO NOTHING
                        """,
                        (
                            source.source_id,
                            source.owner_id,
                            source.source_type.value,
                            source.source_reference,
                            source.description,
                            source.created_at,
                        ),
                    )

                    cursor.execute(
                        """
                        SELECT owner_id, source_type, source_reference, description
                        FROM elion.memory_sources
                        WHERE source_id = %s
                        """,
                        (source.source_id,),
                    )
                    existing_source = cursor.fetchone()

                    expected_source = (
                        owner_id,
                        source.source_type.value,
                        source.source_reference,
                        source.description,
                    )

                    if existing_source != expected_source:
                        raise ValueError(
                            "A fonte existente não corresponde ao proprietário ou aos dados informados."
                        )

                    cursor.execute(
                        """
                        INSERT INTO elion.memory_version_sources (
                            owner_id, memory_id, version_id, source_id
                        ) VALUES (%s, %s, %s, %s)
                        """,
                        (owner_id, memory_id, version.version_id, source.source_id),
                    )


                cursor.execute(
                    """
                    UPDATE elion.memories
                    SET current_version_id = %s,
                        updated_at = now()
                    WHERE memory_id = %s
                      AND owner_id = %s
                      AND status = 'pending'
                    """,
                    (version.version_id, memory_id, owner_id),
                )
                self._ensure_memory_row_updated(cursor)

    def get_memory_versions(self, memory_id, owner_id):
        """Recupera o histórico completo de versões de uma memória."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")

        with self.connection_factory() as connection:
            self._set_user_context(connection, owner_id)
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        v.version_id, v.memory_id, v.version_number,
                        v.content, v.confidence, v.previous_version_id,
                        v.created_at, vs.source_id
                    FROM elion.memory_versions v
                    LEFT JOIN elion.memory_version_sources vs
                      ON vs.memory_id = v.memory_id
                     AND vs.version_id = v.version_id
                     AND vs.owner_id = v.owner_id
                    WHERE v.memory_id = %s
                      AND v.owner_id = %s
                    ORDER BY v.version_number, vs.source_id
                    """,
                    (memory_id, owner_id),
                )
                rows = cursor.fetchall()

        versions = {}
        for row in rows:
            version_id = row[0]
            if version_id not in versions:
                versions[version_id] = {
                    "data": row[:7],
                    "sources": [],
                }
            if row[7] is not None:
                versions[version_id]["sources"].append(row[7])

        return tuple(
            MemoryVersion(
                version_id=data["data"][0],
                memory_id=data["data"][1],
                version_number=data["data"][2],
                content=data["data"][3],
                confidence=data["data"][4],
                previous_version_id=data["data"][5],
                created_at=data["data"][6],
                source_ids=tuple(data["sources"]),
            )
            for data in versions.values()
        )

    def get_memory_version(self, memory_id, owner_id, version_id):
        """Recupera uma versão específica, respeitando o proprietário."""
        self._validate_uuid(memory_id, "memory_id")
        self._validate_uuid(owner_id, "owner_id")
        self._validate_uuid(version_id, "version_id")

        versions = self.get_memory_versions(memory_id, owner_id)
        return next(
            (version for version in versions if version.version_id == version_id),
            None,
        )
