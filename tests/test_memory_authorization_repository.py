from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import AuthorizationOperation, AuthorizationStatus
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)


def make_connection():
    from unittest.mock import MagicMock

    connection = MagicMock()
    connection.__enter__.return_value = connection
    connection.__exit__.return_value = False

    cursor = MagicMock()
    cursor.__enter__.return_value = cursor
    cursor.__exit__.return_value = False

    connection.cursor.return_value = cursor
    return connection, cursor


def make_authorization():
    return MemoryAuthorization(
        owner_id=uuid4(),
        resource_id=uuid4(),
        operation=AuthorizationOperation.SAVE,
    )


def test_save_authorization_executes_insert():
    connection, cursor = make_connection()
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )
    authorization = make_authorization()

    repository.save_authorization(authorization)

    assert cursor.execute.call_count == 1
    assert connection.execute.call_count == 2
    assert "INSERT INTO elion.memory_authorizations" in cursor.execute.call_args[0][0]


def test_save_authorization_rejects_invalid_object():
    connection, _ = make_connection()
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    with pytest.raises(TypeError):
        repository.save_authorization("invalid")

    connection.cursor.assert_not_called()


def test_save_authorization_rejects_non_pending_status():
    connection, _ = make_connection()
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    authorization = MemoryAuthorization(
        owner_id=uuid4(),
        resource_id=uuid4(),
        operation=AuthorizationOperation.SAVE,
        status=AuthorizationStatus.GRANTED,
        created_at=datetime.now(timezone.utc),
        confirmation_reference="test-confirmation",
        granted_at=datetime.now(timezone.utc) + timedelta(seconds=1),
    )

    with pytest.raises(ValueError):
        repository.save_authorization(authorization)

    connection.cursor.assert_not_called()


def test_get_authorization_returns_authorization():
    connection, cursor = make_connection()
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )
    authorization = make_authorization()

    cursor.fetchone.return_value = (
        authorization.owner_id,
        authorization.resource_id,
        authorization.operation.value,
        authorization.authorization_id,
        authorization.status.value,
        authorization.confirmation_reference,
        authorization.created_at,
        authorization.granted_at,
        authorization.denied_at,
        authorization.revoked_at,
        authorization.expires_at,
    )

    result = repository.get_authorization(
        authorization.authorization_id,
        authorization.owner_id,
    )

    assert result == authorization
    assert cursor.execute.call_count == 1
    assert connection.execute.call_count == 2


def test_get_authorization_returns_none_when_not_found():
    connection, cursor = make_connection()
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )
    cursor.fetchone.return_value = None

    result = repository.get_authorization(uuid4(), uuid4())

    assert result is None


def test_get_authorization_rejects_invalid_ids():
    connection, _ = make_connection()
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    with pytest.raises(TypeError):
        repository.get_authorization("invalid", uuid4())

    with pytest.raises(TypeError):
        repository.get_authorization(uuid4(), "invalid")

    connection.cursor.assert_not_called()
