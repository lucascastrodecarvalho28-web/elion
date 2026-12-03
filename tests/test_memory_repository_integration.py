import os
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


def test_save_memory_in_real_postgres():
    database_url = os.getenv("ELION_TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("ELION_TEST_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_id = uuid4()
    source_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_id,
        memory_id=memory_id,
    )

    version = MemoryVersion(
        memory_id=memory_id,
        version_id=version_id,
        version_number=1,
        content="Prefere respostas objetivas.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test",
        source_id=source_id,
    )

    with psycopg.connect(database_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository = MemoryRepository(
            connection_factory=lambda: psycopg.connect(database_url)
        )
        repository.save_memory(memory, version, [source])

        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, loaded_sources = loaded

        assert loaded_memory.memory_id == memory_id
        assert loaded_version.content == "Prefere respostas objetivas."
        assert loaded_version.version_number == 1
        assert len(loaded_sources) == 1
        assert loaded_sources[0].source_id == source_id

        assert repository.get_memory(memory_id, uuid4()) is None

        with psycopg.connect(database_url) as connection:
            result = connection.execute(
                """
                SELECT m.category, v.content, s.source_type
                FROM elion.memories m
                JOIN elion.memory_versions v
                    ON v.memory_id = m.memory_id
                   AND v.version_id = m.current_version_id
                JOIN elion.memory_version_sources vs
                    ON vs.version_id = v.version_id
                JOIN elion.memory_sources s
                    ON s.source_id = vs.source_id
                WHERE m.memory_id = %s
                  AND m.owner_id = %s
                """,
                (memory_id, owner_id),
            ).fetchone()

        assert result == (
            "preference",
            "Prefere respostas objetivas.",
            "user_instruction",
        )

    finally:
        with psycopg.connect(database_url) as connection:
            connection.execute(
                "DELETE FROM elion.memory_version_sources WHERE memory_id = %s",
                (memory_id,),
            )
            connection.execute(
                "DELETE FROM elion.memory_sources WHERE owner_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.memory_versions WHERE memory_id = %s",
                (memory_id,),
            )
            connection.execute(
                "DELETE FROM elion.memories WHERE memory_id = %s",
                (memory_id,),
            )
            connection.execute(
                "DELETE FROM elion.elion_users WHERE user_id = %s",
                (owner_id,),
            )
