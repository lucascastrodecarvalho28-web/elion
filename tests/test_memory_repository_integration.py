import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import psycopg
import pytest

from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)
from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import (
    AuthorizationOperation,
    InformationNature,
    MemoryCategory,
    MemoryStatus,
    SensitivityLevel,
    SourceType,
)
from elion.core.memory.models import Memory
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion


def test_save_memory_in_real_postgres():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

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

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository = MemoryRepository()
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

        with psycopg.connect(admin_url) as connection:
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
        with psycopg.connect(admin_url) as connection:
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


def test_add_version_reuses_existing_source_in_real_postgres():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Prefere respostas objetivas.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Prefere respostas objetivas e organizadas.",
        confidence=0.98,
        previous_version_id=version_1_id,
        source_ids=(source_id,),
    )

    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-reused-source",
        source_id=source_id,
    )

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository = MemoryRepository()

        repository.save_memory(memory, version_1, [source])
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
        assert loaded_version.content == (
            "Prefere respostas objetivas e organizadas."
        )
        assert len(loaded_sources) == 1
        assert loaded_sources[0].source_id == source_id

        with psycopg.connect(admin_url) as connection:
            source_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_sources
                WHERE source_id = %s AND owner_id = %s
                """,
                (source_id, owner_id),
            ).fetchone()[0]

            association_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_version_sources
                WHERE memory_id = %s AND source_id = %s
                """,
                (memory_id, source_id),
            ).fetchone()[0]

        assert source_count == 1
        assert association_count == 2

    finally:
        with psycopg.connect(admin_url) as connection:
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


def test_add_version_rejects_existing_source_with_different_data():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Conteúdo original.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Conteúdo alterado.",
        confidence=0.98,
        previous_version_id=version_1_id,
        source_ids=(source_id,),
    )

    original_source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-original",
        source_id=source_id,
    )

    conflicting_source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-different",
        source_id=source_id,
    )

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository = MemoryRepository()

        repository.save_memory(memory, version_1, [original_source])

        with pytest.raises(ValueError, match="fonte existente"):
            repository.add_version(
                memory_id,
                owner_id,
                version_2,
                [conflicting_source],
            )

        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, loaded_sources = loaded

        assert loaded_memory.current_version_id == version_1_id
        assert loaded_version.version_id == version_1_id
        assert loaded_version.version_number == 1
        assert loaded_version.content == "Conteúdo original."
        assert len(loaded_sources) == 1
        assert loaded_sources[0].source_reference == (
            "integration-test-original"
        )

        with psycopg.connect(admin_url) as connection:
            version_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_versions
                WHERE memory_id = %s
                """,
                (memory_id,),
            ).fetchone()[0]

        assert version_count == 1

    finally:
        with psycopg.connect(admin_url) as connection:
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


def test_add_version_rejects_memory_from_another_owner():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    other_owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Conteúdo privado do usuário A.",
        confidence=0.95,
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Tentativa de alteração indevida.",
        confidence=0.98,
        previous_version_id=version_1_id,
    )

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (other_owner_id,),
        )

    try:
        repository = MemoryRepository()

        repository.save_memory(memory, version_1)

        with pytest.raises(ValueError, match="Memória não encontrada"):
            repository.add_version(
                memory_id,
                other_owner_id,
                version_2,
            )

        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, _ = loaded

        assert loaded_memory.current_version_id == version_1_id
        assert loaded_version.version_id == version_1_id
        assert loaded_version.content == "Conteúdo privado do usuário A."

        with psycopg.connect(admin_url) as connection:
            version_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_versions
                WHERE memory_id = %s
                """,
                (memory_id,),
            ).fetchone()[0]

        assert version_count == 1

    finally:
        with psycopg.connect(admin_url) as connection:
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
            connection.execute(
                "DELETE FROM elion.elion_users WHERE user_id = %s",
                (other_owner_id,),
            )


def test_save_memory_rolls_back_when_source_insert_fails():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    existing_owner_id = uuid4()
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
        content="Memória que não deve ser persistida.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-rollback",
        source_id=source_id,
    )

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (existing_owner_id,),
        )
        connection.execute(
            """
            INSERT INTO elion.memory_sources (
                source_id, owner_id, source_type, source_reference
            ) VALUES (%s, %s, %s, %s)
            """,
            (
                source_id,
                existing_owner_id,
                SourceType.USER_INSTRUCTION.value,
                "integration-test-existing-source",
            ),
        )

    try:
        repository = MemoryRepository()

        with pytest.raises(psycopg.errors.UniqueViolation):
            repository.save_memory(memory, version, [source])

        with psycopg.connect(admin_url) as connection:
            memory_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memories WHERE memory_id = %s",
                (memory_id,),
            ).fetchone()[0]

            version_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_versions WHERE memory_id = %s",
                (memory_id,),
            ).fetchone()[0]

            source_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_sources WHERE source_id = %s",
                (source_id,),
            ).fetchone()[0]

            original_source = connection.execute(
                """
                SELECT owner_id, source_reference
                FROM elion.memory_sources
                WHERE source_id = %s
                """,
                (source_id,),
            ).fetchone()

        assert memory_count == 0
        assert version_count == 0
        assert source_count == 1
        assert original_source == (
            existing_owner_id,
            "integration-test-existing-source",
        )

    finally:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                "DELETE FROM elion.memory_sources WHERE source_id = %s",
                (source_id,),
            )
            connection.execute(
                "DELETE FROM elion.elion_users WHERE user_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.elion_users WHERE user_id = %s",
                (existing_owner_id,),
            )


def test_add_version_rolls_back_when_source_association_fails():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_1_id = uuid4()
    source_2_id = uuid4()

    suffix = uuid4().hex
    function_name = f"fail_memory_source_{suffix}"
    trigger_name = f"fail_memory_trigger_{suffix}"

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Conteúdo original.",
        confidence=0.95,
        source_ids=(source_1_id,),
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Nova versão que deve sofrer rollback.",
        confidence=0.98,
        previous_version_id=version_1_id,
        source_ids=(source_2_id,),
    )

    source_1 = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-original",
        source_id=source_1_id,
    )

    source_2 = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-new",
        source_id=source_2_id,
    )

    suffix = uuid4().hex
    function_name = f"fail_memory_source_insert_{suffix}"
    trigger_name = f"fail_memory_source_insert_trigger_{suffix}"

    repository = MemoryRepository()

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository.save_memory(memory, version_1, [source_1])

        with psycopg.connect(admin_url) as connection:
            connection.execute(
                f"""
                CREATE FUNCTION elion.{function_name}()
                RETURNS trigger
                LANGUAGE plpgsql
                AS $$
                BEGIN
                    RAISE EXCEPTION 'Falha simulada na associação da fonte';
                END;
                $$
                """
            )

            connection.execute(
                f"""
                CREATE TRIGGER {trigger_name}
                BEFORE INSERT ON elion.memory_version_sources
                FOR EACH ROW
                EXECUTE FUNCTION elion.{function_name}()
                """
            )

        with pytest.raises(
            psycopg.errors.RaiseException,
            match="Falha simulada na associação da fonte",
        ):
            repository.add_version(
                memory_id,
                owner_id,
                version_2,
                [source_2],
            )

        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, loaded_sources = loaded

        assert loaded_memory.current_version_id == version_1_id
        assert loaded_version.version_id == version_1_id
        assert loaded_version.content == "Conteúdo original."
        assert len(loaded_sources) == 1
        assert loaded_sources[0].source_id == source_1_id

        with psycopg.connect(admin_url) as connection:
            version_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_versions WHERE version_id = %s",
                (version_2_id,),
            ).fetchone()[0]

            source_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_sources WHERE source_id = %s",
                (source_2_id,),
            ).fetchone()[0]

        assert version_count == 0
        assert source_count == 0

    finally:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                f"DROP TRIGGER IF EXISTS {trigger_name} ON elion.memory_version_sources"
            )
            connection.execute(
                f"DROP FUNCTION IF EXISTS elion.{function_name}()"
            )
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


def test_add_version_rolls_back_when_current_version_update_fails():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_1_id = uuid4()
    source_2_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Conteúdo original.",
        confidence=0.95,
        source_ids=(source_1_id,),
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Nova versão que deve sofrer rollback.",
        confidence=0.98,
        previous_version_id=version_1_id,
        source_ids=(source_2_id,),
    )

    source_1 = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-original",
        source_id=source_1_id,
    )

    source_2 = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-new",
        source_id=source_2_id,
    )

    suffix = uuid4().hex
    function_name = f"fail_memory_current_version_update_{suffix}"
    trigger_name = f"fail_memory_current_version_update_trigger_{suffix}"

    repository = MemoryRepository()

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository.save_memory(memory, version_1, [source_1])

        with psycopg.connect(admin_url) as connection:
            connection.execute(
                f"""
                CREATE FUNCTION elion.{function_name}()
                RETURNS trigger
                LANGUAGE plpgsql
                AS $$
                BEGIN
                    RAISE EXCEPTION 'Falha simulada na atualização da versão atual';
                END;
                $$
                """
            )

            connection.execute(
                f"""
                CREATE TRIGGER {trigger_name}
                BEFORE UPDATE ON elion.memories
                FOR EACH ROW
                EXECUTE FUNCTION elion.{function_name}()
                """
            )

        with pytest.raises(
            psycopg.errors.RaiseException,
            match="Falha simulada na atualização da versão atual",
        ):
            repository.add_version(
                memory_id,
                owner_id,
                version_2,
                [source_2],
            )

        loaded = repository.get_memory(memory_id, owner_id)

        assert loaded is not None
        loaded_memory, loaded_version, loaded_sources = loaded

        assert loaded_memory.current_version_id == version_1_id
        assert loaded_version.version_id == version_1_id
        assert loaded_version.content == "Conteúdo original."
        assert len(loaded_sources) == 1
        assert loaded_sources[0].source_id == source_1_id

        with psycopg.connect(admin_url) as connection:
            version_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_versions WHERE version_id = %s",
                (version_2_id,),
            ).fetchone()[0]

            source_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_sources WHERE source_id = %s",
                (source_2_id,),
            ).fetchone()[0]

        assert version_count == 0
        assert source_count == 0

    finally:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                f"DROP TRIGGER IF EXISTS {trigger_name} ON elion.memories"
            )
            connection.execute(
                f"DROP FUNCTION IF EXISTS elion.{function_name}()"
            )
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


def test_get_memory_versions_in_real_postgres():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    other_owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_1_id = uuid4()
    source_2_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )

    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Prefere respostas objetivas.",
        confidence=0.95,
        source_ids=(source_1_id,),
    )

    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Prefere respostas objetivas e organizadas.",
        confidence=0.98,
        previous_version_id=version_1_id,
        source_ids=(source_2_id,),
    )

    source_1 = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-history-original",
        source_id=source_1_id,
    )

    source_2 = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-history-updated",
        source_id=source_2_id,
    )

    repository = MemoryRepository()

    try:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
                (owner_id,),
            )
            connection.execute(
                "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
                (other_owner_id,),
            )

        repository.save_memory(memory, version_1, [source_1])
        repository.add_version(
            memory_id, owner_id, version_2, [source_2]
        )

        history = repository.get_memory_versions(memory_id, owner_id)

        assert len(history) == 2
        assert [item.version_number for item in history] == [1, 2]
        assert history[0].content == "Prefere respostas objetivas."
        assert history[1].content == (
            "Prefere respostas objetivas e organizadas."
        )
        assert history[0].source_ids == (source_1_id,)
        assert history[1].source_ids == (source_2_id,)

        selected = repository.get_memory_version(
            memory_id, owner_id, version_1_id
        )
        assert selected is not None
        assert selected.content == "Prefere respostas objetivas."

        assert repository.get_memory_versions(
            memory_id, other_owner_id
        ) == ()

    finally:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                "DELETE FROM elion.memory_version_sources WHERE memory_id = %s",
                (memory_id,),
            )
            connection.execute(
                "DELETE FROM elion.memory_sources WHERE source_id IN (%s, %s)",
                (source_1_id, source_2_id),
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
                "DELETE FROM elion.elion_users WHERE user_id IN (%s, %s)",
                (owner_id, other_owner_id),
            )


def test_save_memory_rolls_back_when_source_association_fails():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_id = uuid4()
    source_id = uuid4()

    suffix = uuid4().hex
    function_name = f"fail_save_memory_source_{suffix}"
    trigger_name = f"fail_save_memory_source_trigger_{suffix}"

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
        content="Conteúdo que deve sofrer rollback.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-save-memory-association",
        source_id=source_id,
    )

    prepared = False
    trigger_installed = False

    try:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
                (owner_id,),
            )

        prepared = True

        with psycopg.connect(admin_url) as connection:
            connection.execute(
                f"""
                CREATE FUNCTION elion.{function_name}()
                RETURNS trigger
                LANGUAGE plpgsql
                AS $$
                BEGIN
                    RAISE EXCEPTION
                        'Falha simulada na associação de save_memory';
                END;
                $$
                """
            )

            connection.execute(
                f"""
                CREATE TRIGGER {trigger_name}
                BEFORE INSERT ON elion.memory_version_sources
                FOR EACH ROW
                EXECUTE FUNCTION elion.{function_name}()
                """
            )

        trigger_installed = True

        repository = MemoryRepository()

        with pytest.raises(
            psycopg.errors.RaiseException,
            match="Falha simulada na associação de save_memory",
        ):
            repository.save_memory(memory, version, [source])

        with psycopg.connect(admin_url) as connection:
            memory_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memories WHERE memory_id = %s",
                (memory_id,),
            ).fetchone()[0]

            version_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_versions WHERE version_id = %s",
                (version_id,),
            ).fetchone()[0]

            source_count = connection.execute(
                "SELECT COUNT(*) FROM elion.memory_sources WHERE source_id = %s",
                (source_id,),
            ).fetchone()[0]

            association_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_version_sources
                WHERE memory_id = %s
                """,
                (memory_id,),
            ).fetchone()[0]

        assert memory_count == 0
        assert version_count == 0
        assert source_count == 0
        assert association_count == 0

    finally:
        with psycopg.connect(admin_url) as connection:
            if trigger_installed:
                connection.execute(
                    f"""
                    DROP TRIGGER IF EXISTS {trigger_name}
                    ON elion.memory_version_sources
                    """
                )
                connection.execute(
                    f"DROP FUNCTION IF EXISTS elion.{function_name}()"
                )

            if prepared:
                connection.execute(
                    "DELETE FROM elion.memory_version_sources WHERE memory_id = %s",
                    (memory_id,),
                )
                connection.execute(
                    "DELETE FROM elion.memory_sources WHERE source_id = %s",
                    (source_id,),
                )
                connection.execute(
                    "DELETE FROM elion.memory_versions WHERE version_id = %s",
                    (version_id,),
                )
                connection.execute(
                    "DELETE FROM elion.memories WHERE memory_id = %s",
                    (memory_id,),
                )
                connection.execute(
                    "DELETE FROM elion.elion_users WHERE user_id = %s",
                    (owner_id,),
                )


def test_save_memory_rollback_clears_transaction_context_on_same_connection():
    from contextlib import contextmanager

    backend_url = os.getenv("ELION_MEMORY_DATABASE_URL")
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    memory_role = os.getenv(
        "ELION_LAB_MEMORY_ROLE",
        "elion_memory_login",
    )

    if not backend_url:
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_id = uuid4()
    source_id = uuid4()

    suffix = uuid4().hex
    function_name = f"check_save_context_{suffix}"
    trigger_name = f"check_save_context_trigger_{suffix}"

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
        content="Contexto transacional de teste.",
        confidence=0.95,
        source_ids=(source_id,),
    )

    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-test-context-cleanup",
        source_id=source_id,
    )

    prepared = False
    function_created = False
    trigger_created = False
    backend_connection = None

    try:
        with psycopg.connect(admin_url) as admin:
            admin.execute(
                "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
                (owner_id,),
            )

        prepared = True

        with psycopg.connect(admin_url) as admin:
            admin.execute(
                f"""
                CREATE FUNCTION elion.{function_name}()
                RETURNS trigger
                LANGUAGE plpgsql
                AS $$
                BEGIN
                    IF current_user <> 'elion_backend'
                       OR current_setting(
                           'app.current_user_id', true
                       ) IS DISTINCT FROM '{owner_id}'
                    THEN
                        RAISE EXCEPTION
                            'Contexto transacional incorreto';
                    END IF;

                    RAISE EXCEPTION
                        'Falha simulada para testar limpeza do contexto';
                END;
                $$
                """
            )
            function_created = True

            admin.execute(
                f"""
                CREATE TRIGGER {trigger_name}
                BEFORE INSERT ON elion.memory_version_sources
                FOR EACH ROW
                EXECUTE FUNCTION elion.{function_name}()
                """
            )
            trigger_created = True

        backend_connection = psycopg.connect(
            backend_url,
            connect_timeout=10,
            sslmode="require",
        )

        with backend_connection.transaction():
            initial_context = backend_connection.execute(
                """
                SELECT
                    session_user,
                    current_user,
                    current_setting('app.current_user_id', true)
                """
            ).fetchone()

        @contextmanager
        def keep_connection_open():
            try:
                yield backend_connection
            except BaseException:
                backend_connection.rollback()
                raise
            else:
                backend_connection.commit()

        repository = MemoryRepository(
            connection_factory=keep_connection_open
        )

        with pytest.raises(
            psycopg.errors.RaiseException,
            match="Falha simulada para testar limpeza do contexto",
        ):
            repository.save_memory(memory, version, [source])

        assert not backend_connection.closed

        with backend_connection.transaction():
            final_context = backend_connection.execute(
                """
                SELECT
                    session_user,
                    current_user,
                    current_setting('app.current_user_id', true)
                """
            ).fetchone()

        assert initial_context[0] == memory_role
        assert initial_context[1] == memory_role

        assert final_context[0] == initial_context[0]
        assert final_context[1] == initial_context[1]
        assert final_context[2] in (None, "")
        assert final_context[2] != str(owner_id)

    finally:
        if backend_connection is not None:
            backend_connection.close()

        with psycopg.connect(admin_url) as admin:
            if trigger_created:
                admin.execute(
                    f"""
                    DROP TRIGGER IF EXISTS {trigger_name}
                    ON elion.memory_version_sources
                    """
                )

            if function_created:
                admin.execute(
                    f"DROP FUNCTION IF EXISTS elion.{function_name}()"
                )

            if prepared:
                admin.execute(
                    "DELETE FROM elion.memory_version_sources WHERE memory_id = %s",
                    (memory_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memory_sources WHERE source_id = %s",
                    (source_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memory_versions WHERE version_id = %s",
                    (version_id,),
                )
                admin.execute(
                    "DELETE FROM elion.memories WHERE memory_id = %s",
                    (memory_id,),
                )
                admin.execute(
                    "DELETE FROM elion.elion_users WHERE user_id = %s",
                    (owner_id,),
                )


def test_list_active_memories_in_real_postgres():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_a, owner_b = uuid4(), uuid4()
    now = datetime.now(timezone.utc)

    def build_memory(
        owner_id,
        *,
        status=MemoryStatus.ACTIVE,
        sensitivity=SensitivityLevel.COMMON,
        valid_from=None,
        valid_until=None,
        content="Memória ativa.",
        source_ids=(),
    ):
        memory_id = uuid4()
        version_id = uuid4()
        memory = Memory(
            owner_id=owner_id,
            memory_id=memory_id,
            category=MemoryCategory.PREFERENCE,
            nature=InformationNature.EXPLICIT,
            sensitivity=sensitivity,
            status=status,
            current_version_id=version_id,
            valid_from=valid_from,
            valid_until=valid_until,
        )
        version = MemoryVersion(
            memory_id=memory_id,
            version_id=version_id,
            version_number=1,
            content=content,
            confidence=0.95,
            source_ids=source_ids,
        )
        return memory, version

    def insert_granted_authorization(
        connection,
        owner_id,
        memory_id,
        created_at,
    ):
        connection.execute(
            """
            INSERT INTO elion.memory_authorizations (
                owner_id,
                resource_id,
                operation,
                status,
                confirmation_reference,
                created_at,
                granted_at
            ) VALUES (%s, %s, 'save', 'granted', %s, %s, %s)
            """,
            (
                owner_id,
                memory_id,
                f"integration-setup:{memory_id}",
                created_at,
                created_at,
            ),
        )

    def insert_via_admin(memory, version, sources=()):
        initial_status = (
            MemoryStatus.PENDING.value
            if memory.status == MemoryStatus.ACTIVE
            else memory.status.value
        )
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                """
                INSERT INTO elion.memories (
                    memory_id, owner_id, category, nature, sensitivity,
                    status, current_version_id, created_at, updated_at,
                    valid_from, valid_until
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    memory.memory_id,
                    memory.owner_id,
                    memory.category.value,
                    memory.nature.value,
                    memory.sensitivity.value,
                    initial_status,
                    memory.current_version_id,
                    memory.created_at,
                    memory.updated_at,
                    memory.valid_from,
                    memory.valid_until,
                ),
            )
            connection.execute(
                """
                INSERT INTO elion.memory_versions (
                    version_id, memory_id, owner_id, version_number,
                    content, confidence, previous_version_id, created_at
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
                connection.execute(
                    """
                    INSERT INTO elion.memory_sources (
                        source_id, owner_id, source_type, source_reference,
                        description, created_at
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
                connection.execute(
                    """
                    INSERT INTO elion.memory_version_sources (
                        owner_id, memory_id, version_id, source_id
                    ) VALUES (%s, %s, %s, %s)
                    """,
                    (
                        memory.owner_id,
                        memory.memory_id,
                        version.version_id,
                        source.source_id,
                    ),
                )
            if memory.status == MemoryStatus.ACTIVE:
                insert_granted_authorization(
                    connection,
                    memory.owner_id,
                    memory.memory_id,
                    memory.created_at,
                )
                connection.execute(
                    """
                    UPDATE elion.memories
                    SET status = 'active',
                        updated_at = %s
                    WHERE memory_id = %s AND owner_id = %s
                    """,
                    (
                        memory.updated_at,
                        memory.memory_id,
                        memory.owner_id,
                    ),
                )

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s), (%s)",
            (owner_a, owner_b),
        )

    try:
        repository = MemoryRepository()

        first_source = MemorySource(
            owner_id=owner_a,
            source_type=SourceType.USER_INSTRUCTION,
            source_reference="integration-test-active-1",
            source_id=uuid4(),
        )
        second_source = MemorySource(
            owner_id=owner_a,
            source_type=SourceType.USER_INSTRUCTION,
            source_reference="integration-test-active-2",
            source_id=uuid4(),
        )
        active_memory, active_version = build_memory(
            owner_a,
            content="Memória ativa válida.",
            source_ids=(first_source.source_id, second_source.source_id),
        )
        insert_via_admin(
            active_memory,
            active_version,
            [first_source, second_source],
        )

        excluded = [
            build_memory(owner_a, status=MemoryStatus.PENDING),
            build_memory(owner_a, status=MemoryStatus.SUPERSEDED),
            build_memory(owner_a, status=MemoryStatus.ARCHIVED),
            build_memory(owner_a, status=MemoryStatus.EXPIRED),
            build_memory(owner_a, status=MemoryStatus.DELETED),
            build_memory(
                owner_a,
                valid_from=now - timedelta(days=2),
                valid_until=now - timedelta(days=1),
            ),
            build_memory(owner_a, valid_from=now + timedelta(days=1)),
        ]
        for memory, version in excluded:
            insert_via_admin(memory, version)

        credentials_memory, credentials_version = build_memory(
            owner_a,
            status=MemoryStatus.PENDING,
            sensitivity=SensitivityLevel.CREDENTIALS,
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            insert_via_admin(credentials_memory, credentials_version)

        other_owner_source = MemorySource(
            owner_id=owner_b,
            source_type=SourceType.USER_INSTRUCTION,
            source_reference="integration-test-other-owner",
            source_id=uuid4(),
        )
        other_owner_memory, other_owner_version = build_memory(
            owner_b,
            source_ids=(other_owner_source.source_id,),
        )
        insert_via_admin(
            other_owner_memory,
            other_owner_version,
            [other_owner_source],
        )

        updated_memory, first_version = build_memory(
            owner_a,
            status=MemoryStatus.PENDING,
            content="Versão antiga.",
        )
        insert_via_admin(updated_memory, first_version)
        second_version = MemoryVersion(
            memory_id=updated_memory.memory_id,
            version_id=uuid4(),
            version_number=2,
            content="Versão atual.",
            confidence=0.98,
            previous_version_id=first_version.version_id,
        )
        repository.add_version(
            updated_memory.memory_id,
            owner_a,
            second_version,
        )
        with psycopg.connect(admin_url) as connection:
            insert_granted_authorization(
                connection,
                owner_a,
                updated_memory.memory_id,
                updated_memory.created_at,
            )
            connection.execute(
                """
                UPDATE elion.memories
                SET status = 'active',
                    updated_at = now()
                WHERE memory_id = %s AND owner_id = %s
                """,
                (updated_memory.memory_id, owner_a),
            )

        results = repository.list_active_memories(owner_a)
        by_memory_id = {
            memory.memory_id: (memory, version)
            for memory, version in results
        }

        assert set(by_memory_id) == {
            active_memory.memory_id,
            updated_memory.memory_id,
        }
        _, active_loaded_version = by_memory_id[active_memory.memory_id]
        assert active_loaded_version.content == "Memória ativa válida."
        assert set(active_loaded_version.source_ids) == {
            first_source.source_id,
            second_source.source_id,
        }
        assert len(active_loaded_version.source_ids) == 2
        assert (
            other_owner_source.source_id
            not in active_loaded_version.source_ids
        )
        assert by_memory_id[updated_memory.memory_id][1].version_id == (
            second_version.version_id
        )
        assert by_memory_id[updated_memory.memory_id][1].content == (
            "Versão atual."
        )

        for memory, _ in excluded:
            assert memory.memory_id not in by_memory_id

        other_results = repository.list_active_memories(owner_b)
        assert [
            memory.memory_id for memory, _ in other_results
        ] == [other_owner_memory.memory_id]
        assert other_results[0][1].source_ids == (
            other_owner_source.source_id,
        )
    finally:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                "DELETE FROM elion.memory_version_sources "
                "WHERE owner_id IN (%s, %s)",
                (owner_a, owner_b),
            )
            connection.execute(
                "DELETE FROM elion.memory_authorizations "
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


def test_add_version_rejects_active_memory_in_real_postgres():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    owner_id = uuid4()
    memory_id = uuid4()
    version_1_id = uuid4()
    version_2_id = uuid4()
    source_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        current_version_id=version_1_id,
        memory_id=memory_id,
    )
    version_1 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_1_id,
        version_number=1,
        content="Texto consentido pelo usuário.",
        confidence=0.95,
        source_ids=(source_id,),
    )
    version_2 = MemoryVersion(
        memory_id=memory_id,
        version_id=version_2_id,
        version_number=2,
        content="Texto não autorizado.",
        confidence=0.99,
        previous_version_id=version_1_id,
        source_ids=(source_id,),
    )
    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="integration-active-add-version-rejected",
        source_id=source_id,
    )

    repository = MemoryRepository()
    authorization_repository = MemoryAuthorizationRepository()

    with psycopg.connect(admin_url) as connection:
        connection.execute(
            "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
            (owner_id,),
        )

    try:
        repository.save_memory(memory, version_1, [source])

        authorization = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=memory_id,
            operation=AuthorizationOperation.SAVE,
        )
        authorization_repository.save_authorization(authorization)
        authorization_repository.grant_authorization(
            authorization.authorization_id,
            owner_id,
            "integration-confirmation-add-version",
            target_version_id=version_1_id,
        )
        repository.activate_memory(
            memory_id,
            owner_id,
            authorization.authorization_id,
        )

        with pytest.raises(ValueError, match="pendente"):
            repository.add_version(memory_id, owner_id, version_2, [source])

        loaded = repository.get_memory(memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].current_version_id == version_1_id
        assert loaded[1].content == "Texto consentido pelo usuário."

        active = repository.list_active_memories(owner_id)
        assert len(active) == 1
        assert active[0][1].version_id == version_1_id
        assert active[0][1].content == "Texto consentido pelo usuário."

        with psycopg.connect(admin_url) as connection:
            orphan_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_versions
                WHERE version_id = %s
                """,
                (version_2_id,),
            ).fetchone()[0]
            total_versions = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_versions
                WHERE memory_id = %s
                """,
                (memory_id,),
            ).fetchone()[0]

        assert orphan_count == 0
        assert total_versions == 1
    finally:
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                "DELETE FROM elion.memory_version_sources WHERE owner_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.memory_authorizations WHERE owner_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.memory_sources WHERE owner_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.memory_versions WHERE owner_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.memories WHERE owner_id = %s",
                (owner_id,),
            )
            connection.execute(
                "DELETE FROM elion.elion_users WHERE user_id = %s",
                (owner_id,),
            )
