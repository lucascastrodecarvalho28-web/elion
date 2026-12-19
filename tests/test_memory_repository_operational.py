import os
from urllib.parse import urlparse
from uuid import uuid4

import psycopg
import pytest

from elion.core.memory.enums import (
    InformationNature,
    MemoryCategory,
    SensitivityLevel,
    SourceType,
)
from elion.core.memory.models import Memory
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion
from elion.core.memory.postgres_client import create_memory_backend_connection
from elion.core.memory.postgres_context import set_memory_backend_context


def test_memory_repository_operational_role_and_tls():
    backend_url = os.getenv("ELION_MEMORY_DATABASE_URL")
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")

    if not backend_url:
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    memory_role = os.getenv(
        "ELION_LAB_MEMORY_ROLE",
        "elion_memory_login",
    )
    admin_role = os.getenv(
        "ELION_LAB_MEMORY_ADMIN_ROLE",
        "elion_test_admin",
    )

    backend_target = urlparse(backend_url)
    admin_target = urlparse(admin_url)

    assert (
        backend_target.hostname,
        backend_target.port,
        backend_target.path,
    ) == (
        admin_target.hostname,
        admin_target.port,
        admin_target.path,
    ), "As conexões precisam apontar para o mesmo banco."

    assert backend_target.username == memory_role
    assert admin_target.username == admin_role

    owner_id = uuid4()
    other_owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PROJECT,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="ELION possui integração operacional.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="ELION possui integração operacional com TLS.",
        confidence=0.98,
        previous_version_id=version_1_id,
        source_ids=(source_id,),
    )

    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="operational-integration-test",
        source_id=source_id,
    )

    prepared = False

    try:
        # Preparação administrativa dos usuários fictícios.
        with psycopg.connect(admin_url) as admin:
            admin.execute(
                """
                INSERT INTO elion.elion_users (user_id)
                VALUES (%s), (%s)
                """,
                (owner_id, other_owner_id),
            )

        prepared = True

        # Confirma identidade e TLS usando o cliente do ELION.
        with create_memory_backend_connection() as connection:
            assert connection.execute(
                "SELECT current_user"
            ).fetchone()[0] == memory_role

            assert connection.execute(
                """
                SELECT ssl
                FROM pg_stat_ssl
                WHERE pid = pg_backend_pid()
                """
            ).fetchone()[0] is True

        # Usa a factory padrão do MemoryRepository.
        repository = MemoryRepository()

        repository.save_memory(memory, version_1, [source])

        # Testa RLS depois que a memória realmente existe.
        with create_memory_backend_connection() as connection:
            set_memory_backend_context(connection, other_owner_id)
            visible = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memories
                WHERE memory_id = %s
                """,
                (memory_id,),
            ).fetchone()[0]

            assert visible == 0

        # Recuperação pelo proprietário correto.
        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, loaded_sources = loaded

        assert loaded_memory.memory_id == memory_id
        assert loaded_version.version_id == version_1_id
        assert loaded_version.content == version_1.content
        assert len(loaded_sources) == 1
        assert loaded_sources[0].source_id == source_id

        # Isolamento entre proprietários.
        assert repository.get_memory(memory_id, other_owner_id) is None

        # Criação da segunda versão reutilizando a fonte.
        repository.add_version(
            memory_id,
            owner_id,
            version_2,
            [source],
        )

        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, loaded_sources = loaded

        assert loaded_memory.current_version_id == version_2_id
        assert loaded_version.version_id == version_2_id
        assert loaded_version.version_number == 2
        assert loaded_version.previous_version_id == version_1_id
        assert loaded_version.content == version_2.content
        assert len(loaded_sources) == 1

        # Histórico completo.
        history = repository.get_memory_versions(memory_id, owner_id)

        assert len(history) == 2
        assert [version.version_number for version in history] == [1, 2]
        assert history[0].source_ids == (source_id,)
        assert history[1].source_ids == (source_id,)

    finally:
        if prepared:
            # Limpeza administrativa em uma única transação.
            with psycopg.connect(admin_url) as admin:
                admin.execute(
                    """
                    DELETE FROM elion.memory_version_sources
                    WHERE memory_id = %s
                    """,
                    (memory_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memory_versions WHERE version_id = %s",
                    (version_2_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memory_versions WHERE version_id = %s",
                    (version_1_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memories WHERE memory_id = %s",
                    (memory_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memory_sources WHERE owner_id = %s",
                    (owner_id,),
                )
                admin.execute(
                    """
                    DELETE FROM elion.elion_users
                    WHERE user_id IN (%s, %s)
                    """,
                    (owner_id, other_owner_id),
                )
