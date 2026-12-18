from unittest.mock import MagicMock, Mock, patch
from uuid import uuid4

import pytest

from elion.core.memory.enums import (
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


def make_memory_data():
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
        source_reference="test:memory",
        source_id=source_id,
    )

    return memory, version, source


def make_connection():
    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value.__enter__.return_value = (
        connection.cursor.return_value
    )
    return connection


def test_save_memory_persists_memory_version_and_source():
    memory, version, source = make_memory_data()
    connection = make_connection()
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)
    repository.save_memory(memory, version, [source])

    factory.assert_called_once()
    assert connection.cursor.return_value.execute.call_count == 4


@pytest.mark.parametrize(
    "status",
    [
        MemoryStatus.ACTIVE,
        MemoryStatus.SUPERSEDED,
        MemoryStatus.ARCHIVED,
        MemoryStatus.EXPIRED,
        MemoryStatus.DELETED,
    ],
)
def test_save_memory_rejects_non_pending_status_without_opening_connection(
    status,
):
    memory, version, source = make_memory_data()
    memory = Memory(
        owner_id=memory.owner_id,
        category=memory.category,
        nature=memory.nature,
        sensitivity=memory.sensitivity,
        status=status,
        current_version_id=memory.current_version_id,
        memory_id=memory.memory_id,
    )
    factory = Mock()

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="status pending"):
        repository.save_memory(memory, version, [source])

    factory.assert_not_called()


def test_save_memory_rejects_credentials_without_opening_connection():
    memory, version, source = make_memory_data()
    memory = Memory(
        owner_id=memory.owner_id,
        category=memory.category,
        nature=memory.nature,
        sensitivity=SensitivityLevel.CREDENTIALS,
        current_version_id=memory.current_version_id,
        memory_id=memory.memory_id,
    )
    factory = Mock()

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="sensibilidade credentials"):
        repository.save_memory(memory, version, [source])

    factory.assert_not_called()


@pytest.mark.parametrize(
    "sensitivity",
    [
        SensitivityLevel.COMMON,
        SensitivityLevel.PERSONAL,
        SensitivityLevel.SENSITIVE,
    ],
)
def test_save_memory_accepts_pending_memory_with_allowed_sensitivity(
    sensitivity,
):
    memory, version, source = make_memory_data()
    memory = Memory(
        owner_id=memory.owner_id,
        category=memory.category,
        nature=memory.nature,
        sensitivity=sensitivity,
        current_version_id=memory.current_version_id,
        memory_id=memory.memory_id,
    )
    connection = make_connection()
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)
    repository.save_memory(memory, version, [source])

    factory.assert_called_once()
    assert connection.cursor.return_value.execute.call_count == 4


def test_save_pending_memory_then_add_version_keeps_behavior():
    memory, version, source = make_memory_data()
    second_version = MemoryVersion(
        memory_id=memory.memory_id,
        version_id=uuid4(),
        version_number=2,
        content="Nova preferência.",
        confidence=0.98,
        previous_version_id=version.version_id,
    )
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.side_effect = [
        (memory.current_version_id,),
        (1,),
    ]
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)
    repository.save_memory(memory, version, [source])
    repository.add_version(
        memory.memory_id,
        memory.owner_id,
        second_version,
    )

    assert factory.call_count == 2
    assert cursor.execute.call_count == 8


def test_save_memory_rejects_incompatible_version():
    memory, version, source = make_memory_data()
    version = MemoryVersion(
        memory_id=uuid4(),
        version_number=1,
        content="Conteúdo incompatível.",
        confidence=0.9,
    )
    factory = Mock()

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="pertencer à memória"):
        repository.save_memory(memory, version, [source])

    factory.assert_not_called()


def test_save_memory_rejects_source_from_another_owner():
    memory, version, source = make_memory_data()
    foreign_source = MemorySource(
        owner_id=uuid4(),
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="test:foreign",
        source_id=uuid4(),
    )
    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_id=memory.current_version_id,
        version_number=1,
        content="Prefere respostas objetivas.",
        confidence=0.95,
        source_ids=(foreign_source.source_id,),
    )
    factory = Mock()

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="mesmo proprietário"):
        repository.save_memory(memory, version, [foreign_source])

    factory.assert_not_called()


def test_add_version_rejects_incorrect_previous_version():
    memory, _, source = make_memory_data()
    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_number=2,
        content="Nova preferência.",
        confidence=0.9,
        previous_version_id=uuid4(),
    )
    connection = make_connection()
    connection.cursor.return_value.fetchone.return_value = (
        memory.current_version_id,
    )
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="versão atual da memória"):
        repository.add_version(
            memory.memory_id,
            memory.owner_id,
            version,
        )

    assert connection.cursor.return_value.execute.call_count == 1


def test_add_version_rejects_incorrect_version_number():
    memory, _, _ = make_memory_data()
    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_number=3,
        content="Nova preferência.",
        confidence=0.9,
        previous_version_id=memory.current_version_id,
    )
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.side_effect = [
        (memory.current_version_id,),
        (1,),
    ]
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="número da nova versão está incorreto"):
        repository.add_version(
            memory.memory_id,
            memory.owner_id,
            version,
        )

    assert cursor.execute.call_count == 2


def test_add_version_rejects_source_from_another_owner():
    memory, _, _ = make_memory_data()

    foreign_source = MemorySource(
        owner_id=uuid4(),
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="test:foreign-source",
        source_id=uuid4(),
    )

    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_number=2,
        content="Nova preferência.",
        confidence=0.9,
        previous_version_id=memory.current_version_id,
        source_ids=(foreign_source.source_id,),
    )

    factory = Mock()
    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="mesmo proprietário"):
        repository.add_version(
            memory.memory_id,
            memory.owner_id,
            version,
            [foreign_source],
        )

    factory.assert_not_called()


def test_add_version_rejects_nonexistent_memory():
    memory, _, _ = make_memory_data()

    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_number=2,
        content="Nova preferência.",
        confidence=0.9,
        previous_version_id=memory.current_version_id,
    )

    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.return_value = None
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="Memória não encontrada"):
        repository.add_version(
            memory.memory_id,
            memory.owner_id,
            version,
        )

    assert cursor.execute.call_count == 1


def test_add_version_rejects_missing_current_version():
    memory, _, _ = make_memory_data()

    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_number=2,
        content="Nova preferência.",
        confidence=0.9,
        previous_version_id=memory.current_version_id,
    )

    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.side_effect = [
        (memory.current_version_id,),
        None,
    ]
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="Versão atual não encontrada"):
        repository.add_version(
            memory.memory_id,
            memory.owner_id,
            version,
        )

    assert cursor.execute.call_count == 2


def test_get_memory_versions_returns_ordered_history_with_sources():
    memory, version, source = make_memory_data()
    second_version_id = uuid4()
    second_source_id = uuid4()

    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [
        (
            version.version_id, memory.memory_id, 1,
            version.content, version.confidence, None,
            version.created_at, source.source_id,
        ),
        (
            second_version_id, memory.memory_id, 2,
            "Prefere respostas objetivas e organizadas.",
            0.98, version.version_id, version.created_at,
            second_source_id,
        ),
    ]

    repository = MemoryRepository(
        connection_factory=Mock(return_value=connection)
    )
    versions = repository.get_memory_versions(
        memory.memory_id, memory.owner_id
    )

    assert len(versions) == 2
    assert versions[0].version_number == 1
    assert versions[1].version_number == 2
    assert versions[0].source_ids == (source.source_id,)
    assert versions[1].source_ids == (second_source_id,)


def test_get_memory_version_returns_requested_version():
    memory, version, _ = make_memory_data()
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [
        (
            version.version_id, memory.memory_id, 1,
            version.content, version.confidence, None,
            version.created_at, None,
        ),
    ]

    repository = MemoryRepository(
        connection_factory=Mock(return_value=connection)
    )
    result = repository.get_memory_version(
        memory.memory_id, memory.owner_id, version.version_id
    )

    assert result is not None
    assert result.version_id == version.version_id
    assert result.content == version.content


def test_get_memory_version_returns_none_when_version_does_not_exist():
    memory, _, _ = make_memory_data()
    connection = make_connection()
    connection.cursor.return_value.fetchall.return_value = []

    repository = MemoryRepository(
        connection_factory=Mock(return_value=connection)
    )

    result = repository.get_memory_version(
        memory.memory_id, memory.owner_id, uuid4()
    )

    assert result is None

def test_get_memory_versions_returns_version_without_sources():
    memory, version, _ = make_memory_data()

    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [
        (
            version.version_id,
            memory.memory_id,
            1,
            version.content,
            version.confidence,
            None,
            version.created_at,
            None,
        ),
    ]

    repository = MemoryRepository(
        connection_factory=Mock(return_value=connection)
    )

    versions = repository.get_memory_versions(
        memory.memory_id, memory.owner_id
    )

    assert len(versions) == 1
    assert versions[0].version_id == version.version_id
    assert versions[0].source_ids == ()


def test_get_memory_returns_memory_version_and_sources():
    memory, version, source = make_memory_data()
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.side_effect = [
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
        (
            version.version_id,
            version.memory_id,
            version.version_number,
            version.content,
            version.confidence,
            version.previous_version_id,
            version.created_at,
        ),
    ]
    cursor.fetchall.return_value = [
        (
            source.source_id,
            source.owner_id,
            source.source_type.value,
            source.source_reference,
            source.created_at,
            source.description,
        ),
    ]
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)
    result = repository.get_memory(memory.memory_id, memory.owner_id)

    assert result is not None
    loaded_memory, loaded_version, loaded_sources = result
    assert loaded_memory == memory
    assert loaded_version == version
    assert loaded_sources == (source,)
    factory.assert_called_once()
    assert cursor.execute.call_count == 3


def test_get_memory_returns_none_when_memory_does_not_exist():
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.return_value = None
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)
    result = repository.get_memory(uuid4(), uuid4())

    assert result is None
    factory.assert_called_once()
    assert cursor.execute.call_count == 1


def test_get_memory_raises_when_current_version_is_missing():
    memory, _, _ = make_memory_data()
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchone.side_effect = [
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
        None,
    ]
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="Versão atual não encontrada"):
        repository.get_memory(memory.memory_id, memory.owner_id)

    assert cursor.execute.call_count == 2
    cursor.fetchall.assert_not_called()


@pytest.mark.parametrize("invalid_id", ["invalido", "", 123, None])
def test_get_memory_rejects_invalid_uuids_without_opening_connection(
    invalid_id,
):
    factory = Mock()
    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(TypeError, match="memory_id precisa ser um UUID"):
        repository.get_memory(invalid_id, uuid4())

    with pytest.raises(TypeError, match="owner_id precisa ser um UUID"):
        repository.get_memory(uuid4(), invalid_id)

    factory.assert_not_called()


@pytest.mark.parametrize("invalid_id", ["invalido", "", 123, None])
def test_add_version_rejects_invalid_uuids_without_opening_connection(
    invalid_id,
):
    memory, _, _ = make_memory_data()
    version = MemoryVersion(
        memory_id=memory.memory_id,
        version_number=2,
        content="Nova preferência.",
        confidence=0.9,
        previous_version_id=memory.current_version_id,
    )
    factory = Mock()
    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(TypeError, match="memory_id precisa ser um UUID"):
        repository.add_version(invalid_id, memory.owner_id, version)

    with pytest.raises(TypeError, match="owner_id precisa ser um UUID"):
        repository.add_version(memory.memory_id, invalid_id, version)

    factory.assert_not_called()


@pytest.mark.parametrize("invalid_id", ["invalido", "", 123, None])
def test_get_memory_versions_rejects_invalid_uuids_without_opening_connection(
    invalid_id,
):
    factory = Mock()
    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(TypeError, match="memory_id precisa ser um UUID"):
        repository.get_memory_versions(invalid_id, uuid4())

    with pytest.raises(TypeError, match="owner_id precisa ser um UUID"):
        repository.get_memory_versions(uuid4(), invalid_id)

    factory.assert_not_called()


@pytest.mark.parametrize("invalid_id", ["invalido", "", 123, None])
def test_get_memory_version_rejects_invalid_uuids_without_opening_connection(
    invalid_id,
):
    factory = Mock()
    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(TypeError, match="memory_id precisa ser um UUID"):
        repository.get_memory_version(invalid_id, uuid4(), uuid4())

    with pytest.raises(TypeError, match="owner_id precisa ser um UUID"):
        repository.get_memory_version(uuid4(), invalid_id, uuid4())

    with pytest.raises(TypeError, match="version_id precisa ser um UUID"):
        repository.get_memory_version(uuid4(), uuid4(), invalid_id)

    factory.assert_not_called()


def make_active_memory_data():
    owner_id = uuid4()
    memory_id = uuid4()
    version_id = uuid4()

    memory = Memory(
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        status=MemoryStatus.ACTIVE,
        current_version_id=version_id,
        memory_id=memory_id,
    )

    version = MemoryVersion(
        memory_id=memory_id,
        version_id=version_id,
        version_number=1,
        content="Prefere respostas objetivas.",
        confidence=0.95,
    )

    return memory, version


def make_active_memory_row(memory, version, source_id=None):
    return (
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
        version.version_id,
        version.memory_id,
        version.version_number,
        version.content,
        version.confidence,
        version.previous_version_id,
        version.created_at,
        source_id,
    )


@pytest.mark.parametrize("invalid_id", ["invalido", "", 123, None])
def test_list_active_memories_rejects_invalid_owner_id_without_opening_connection(
    invalid_id,
):
    factory = Mock()
    repository = MemoryRepository(connection_factory=factory)

    with pytest.raises(TypeError, match="owner_id precisa ser um UUID"):
        repository.list_active_memories(invalid_id)

    factory.assert_not_called()


def test_list_active_memories_applies_owner_context_and_filters():
    memory, version = make_active_memory_data()
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [make_active_memory_row(memory, version)]
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)

    with patch(
        "elion.core.memory.repository.set_memory_backend_context"
    ) as set_context:
        result = repository.list_active_memories(memory.owner_id)

    factory.assert_called_once()
    set_context.assert_called_once_with(connection, memory.owner_id)
    cursor.execute.assert_called_once()
    sql, params = cursor.execute.call_args.args
    assert "m.owner_id = %s" in sql
    assert "m.status = 'active'" in sql
    assert "m.sensitivity <> 'credentials'" in sql
    assert "(m.valid_from IS NULL OR m.valid_from <= now())" in sql
    assert "(m.valid_until IS NULL OR m.valid_until > now())" in sql
    assert "v.version_id = m.current_version_id" in sql
    assert "v.owner_id = m.owner_id" in sql
    assert "LEFT JOIN elion.memory_version_sources vs" in sql
    assert "vs.owner_id = m.owner_id" in sql
    assert "ORDER BY m.updated_at DESC, m.memory_id, vs.source_id" in sql
    assert params == (memory.owner_id,)
    assert len(result) == 1


def test_list_active_memories_maps_rows_to_memory_and_current_version():
    memory, _ = make_active_memory_data()
    current_version = MemoryVersion(
        memory_id=memory.memory_id,
        version_id=memory.current_version_id,
        version_number=2,
        content="Versão atual da memória.",
        confidence=0.98,
        previous_version_id=uuid4(),
    )
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [
        make_active_memory_row(memory, current_version)
    ]

    repository = MemoryRepository(
        connection_factory=Mock(return_value=connection)
    )
    result = repository.list_active_memories(memory.owner_id)

    assert len(result) == 1
    loaded_memory, loaded_version = result[0]
    assert loaded_memory == memory
    assert loaded_version == current_version
    assert loaded_version.version_id == loaded_memory.current_version_id
    assert loaded_version.version_number == 2
    assert loaded_version.source_ids == ()


def test_list_active_memories_loads_source_ids_without_duplicating_memory():
    memory, version = make_active_memory_data()
    first_source_id = uuid4()
    second_source_id = uuid4()
    connection = make_connection()
    cursor = connection.cursor.return_value
    cursor.fetchall.return_value = [
        make_active_memory_row(memory, version, first_source_id),
        make_active_memory_row(memory, version, second_source_id),
    ]

    repository = MemoryRepository(
        connection_factory=Mock(return_value=connection)
    )
    result = repository.list_active_memories(memory.owner_id)

    assert len(result) == 1
    loaded_memory, loaded_version = result[0]
    assert loaded_memory == memory
    assert loaded_version.version_id == memory.current_version_id
    assert loaded_version.source_ids == (first_source_id, second_source_id)


def test_list_active_memories_returns_empty_list_when_no_rows():
    connection = make_connection()
    connection.cursor.return_value.fetchall.return_value = []
    factory = Mock(return_value=connection)

    repository = MemoryRepository(connection_factory=factory)
    result = repository.list_active_memories(uuid4())

    assert result == []
    factory.assert_called_once()
