import os
from uuid import uuid4

import psycopg
import pytest
from psycopg.errors import InsufficientPrivilege

from elion.core.memory.enums import (
    InformationNature,
    MemoryCategory,
    SensitivityLevel,
)
from elion.core.memory.models import Memory
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.versions import MemoryVersion


def test_backend_rls_isolates_memory_owners():
    database_url = os.getenv("ELION_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("ELION_TEST_DATABASE_URL não configurada.")

    owner_a, owner_b = uuid4(), uuid4()
    memory_a, memory_b = uuid4(), uuid4()
    version_a, version_b = uuid4(), uuid4()

    def create_memory(owner_id, memory_id, version_id, content):
        memory = Memory(
            owner_id=owner_id,
            memory_id=memory_id,
            category=MemoryCategory.PREFERENCE,
            nature=InformationNature.EXPLICIT,
            sensitivity=SensitivityLevel.COMMON,
            current_version_id=version_id,
        )
        version = MemoryVersion(
            memory_id=memory_id,
            version_id=version_id,
            version_number=1,
            content=content,
            confidence=0.95,
        )
        return memory, version

    def backend_connection_factory():
        connection = psycopg.connect(database_url)
        connection.execute("SET ROLE elion_backend")
        return connection

    admin_repository = MemoryRepository(
        connection_factory=lambda: psycopg.connect(database_url)
    )
    backend_repository = MemoryRepository(
        connection_factory=backend_connection_factory
    )

    with psycopg.connect(database_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s), (%s)",
            (owner_a, owner_b),
        )

    try:
        data_a = create_memory(
            owner_a, memory_a, version_a, "Memória privada A"
        )
        data_b = create_memory(
            owner_b, memory_b, version_b, "Memória privada B"
        )

        admin_repository.save_memory(*data_a)
        admin_repository.save_memory(*data_b)

        loaded_a = backend_repository.get_memory(memory_a, owner_a)
        assert loaded_a is not None
        assert loaded_a[1].content == "Memória privada A"

        assert backend_repository.get_memory(memory_b, owner_a) is None
        assert backend_repository.get_memory(memory_b, owner_b) is not None

        with psycopg.connect(database_url) as connection:
            connection.execute("SET ROLE elion_backend")
            connection.execute(
                "SELECT set_config('app.current_user_id', %s, true)",
                (str(owner_a),),
            )

            visible = connection.execute(
                "SELECT memory_id FROM elion.memories WHERE memory_id = %s",
                (memory_b,),
            ).fetchall()
            assert visible == []

        with pytest.raises(InsufficientPrivilege):
            with backend_connection_factory() as connection:
                connection.execute(
                    "DELETE FROM elion.memories WHERE memory_id = %s",
                    (memory_a,),
                )

        with pytest.raises(InsufficientPrivilege):
            with backend_connection_factory() as connection:
                connection.execute(
                    "SELECT set_config('app.current_user_id', %s, true)",
                    (str(owner_a),),
                )
                connection.execute(
                    "UPDATE elion.memories SET owner_id = %s "
                    "WHERE memory_id = %s",
                    (owner_b, memory_a),
                )

    finally:
        with psycopg.connect(database_url) as connection:
            connection.execute(
                "DELETE FROM elion.memory_version_sources "
                "WHERE owner_id IN (%s, %s)",
                (owner_a, owner_b),
            )
            connection.execute(
                "DELETE FROM elion.memory_versions "
                "WHERE owner_id IN (%s, %s)",
                (owner_a, owner_b),
            )
            connection.execute(
                "DELETE FROM elion.memories "
                "WHERE owner_id IN (%s, %s)",
                (owner_a, owner_b),
            )
            connection.execute(
                "DELETE FROM elion.memory_sources "
                "WHERE owner_id IN (%s, %s)",
                (owner_a, owner_b),
            )
            connection.execute(
                "DELETE FROM elion.elion_users "
                "WHERE user_id IN (%s, %s)",
                (owner_a, owner_b),
            )
