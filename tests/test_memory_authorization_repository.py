from datetime import datetime, timedelta, timezone
from unittest.mock import Mock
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


def make_authorization_row(authorization):
    return (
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
        authorization.target_version_id,
    )

def test_grant_authorization_updates_pending_with_reference():
    connection, cursor = make_connection()
    authorization = make_authorization()
    version_id = uuid4()
    cursor.fetchone.return_value = make_authorization_row(authorization)
    cursor.rowcount = 1
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    result = repository.grant_authorization(
        authorization.authorization_id,
        authorization.owner_id,
        "owner-confirmation-1",
        target_version_id=version_id,
    )

    assert cursor.execute.call_count == 2
    sql, params = cursor.execute.call_args_list[1][0]
    assert "UPDATE elion.memory_authorizations" in sql
    assert "WHERE authorization_id = %s" in sql
    assert "AND owner_id = %s" in sql
    assert "AND status = 'pending'" in sql
    assert "target_version_id = %s" in sql
    assert "granted_at = %s" in sql
    assert params[0] == AuthorizationStatus.GRANTED.value
    assert params[1] == "owner-confirmation-1"
    assert params[2] == version_id
    assert params[3] == result.granted_at
    assert params[4] == authorization.authorization_id
    assert params[5] == authorization.owner_id
    assert result.status == AuthorizationStatus.GRANTED
    assert result.confirmation_reference == "owner-confirmation-1"
    assert result.target_version_id == version_id
    assert result.granted_at is not None
    assert result.granted_at.tzinfo is not None


@pytest.mark.parametrize("reference", [None, "", "   "])
def test_grant_authorization_rejects_blank_reference_without_update(
    reference,
):
    factory = Mock()
    repository = MemoryAuthorizationRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="confirmation_reference"):
        repository.grant_authorization(
            uuid4(),
            uuid4(),
            reference,
            target_version_id=uuid4(),
        )

    factory.assert_not_called()


def test_deny_authorization_updates_pending_with_reference():
    connection, cursor = make_connection()
    authorization = make_authorization()
    cursor.fetchone.return_value = make_authorization_row(authorization)
    cursor.rowcount = 1
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    result = repository.deny_authorization(
        authorization.authorization_id,
        authorization.owner_id,
        "owner-confirmation-2",
    )

    assert cursor.execute.call_count == 2
    sql, params = cursor.execute.call_args_list[1][0]
    assert "UPDATE elion.memory_authorizations" in sql
    assert "WHERE authorization_id = %s" in sql
    assert "AND owner_id = %s" in sql
    assert "AND status = 'pending'" in sql
    assert "denied_at = %s" in sql
    assert params[0] == AuthorizationStatus.DENIED.value
    assert params[1] == "owner-confirmation-2"
    assert params[2] == result.denied_at
    assert params[3] == authorization.authorization_id
    assert params[4] == authorization.owner_id
    assert result.status == AuthorizationStatus.DENIED
    assert result.confirmation_reference == "owner-confirmation-2"
    assert result.denied_at is not None
    assert result.denied_at.tzinfo is not None


@pytest.mark.parametrize("reference", [None, "", "   "])
def test_deny_authorization_rejects_blank_reference_without_update(
    reference,
):
    factory = Mock()
    repository = MemoryAuthorizationRepository(connection_factory=factory)

    with pytest.raises(ValueError, match="confirmation_reference"):
        repository.deny_authorization(uuid4(), uuid4(), reference)

    factory.assert_not_called()


def test_expire_authorization_updates_pending_with_expires_at():
    connection, cursor = make_connection()
    authorization = make_authorization()
    cursor.fetchone.return_value = make_authorization_row(authorization)
    cursor.rowcount = 1
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )
    expires_at = datetime.now(timezone.utc) + timedelta(days=1)

    result = repository.expire_authorization(
        authorization.authorization_id,
        authorization.owner_id,
        expires_at,
    )

    assert cursor.execute.call_count == 2
    sql, params = cursor.execute.call_args_list[1][0]
    assert "UPDATE elion.memory_authorizations" in sql
    assert "WHERE authorization_id = %s" in sql
    assert "AND owner_id = %s" in sql
    assert "AND status = 'pending'" in sql
    assert "expires_at = %s" in sql
    assert "confirmation_reference" not in sql
    assert params == (
        AuthorizationStatus.EXPIRED.value,
        expires_at,
        authorization.authorization_id,
        authorization.owner_id,
    )
    assert result.status == AuthorizationStatus.EXPIRED
    assert result.expires_at == expires_at
    assert result.granted_at is None
    assert result.denied_at is None


def test_expire_authorization_sets_expires_at_by_default():
    connection, cursor = make_connection()
    authorization = make_authorization()
    cursor.fetchone.return_value = make_authorization_row(authorization)
    cursor.rowcount = 1
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    result = repository.expire_authorization(
        authorization.authorization_id,
        authorization.owner_id,
    )

    sql, params = cursor.execute.call_args_list[1][0]
    assert "expires_at = %s" in sql
    assert params[0] == AuthorizationStatus.EXPIRED.value
    assert params[1] == result.expires_at
    assert result.expires_at is not None
    assert result.expires_at.tzinfo is not None
    assert result.expires_at > authorization.created_at


@pytest.mark.parametrize(
    "transition",
    [
        lambda repository, authorization: repository.grant_authorization(
            authorization.authorization_id,
            uuid4(),
            "owner-confirmation",
            target_version_id=uuid4(),
        ),
        lambda repository, authorization: repository.deny_authorization(
            authorization.authorization_id,
            uuid4(),
            "owner-confirmation",
        ),
        lambda repository, authorization: repository.expire_authorization(
            authorization.authorization_id,
            uuid4(),
        ),
    ],
)
def test_other_owner_cannot_change_authorization(transition):
    connection, cursor = make_connection()
    authorization = make_authorization()
    cursor.fetchone.return_value = None
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    with pytest.raises(ValueError, match="não encontrada"):
        transition(repository, authorization)

    assert cursor.execute.call_count == 1
    assert "UPDATE" not in cursor.execute.call_args[0][0]


@pytest.mark.parametrize(
    "transition",
    [
        lambda repository, authorization: repository.grant_authorization(
            authorization.authorization_id,
            authorization.owner_id,
            "owner-confirmation",
            target_version_id=uuid4(),
        ),
        lambda repository, authorization: repository.deny_authorization(
            authorization.authorization_id,
            authorization.owner_id,
            "owner-confirmation",
        ),
        lambda repository, authorization: repository.expire_authorization(
            authorization.authorization_id,
            authorization.owner_id,
        ),
    ],
)
def test_non_pending_authorization_does_not_change(transition):
    connection, cursor = make_connection()
    now = datetime.now(timezone.utc)
    authorization = MemoryAuthorization(
        owner_id=uuid4(),
        resource_id=uuid4(),
        operation=AuthorizationOperation.SAVE,
        status=AuthorizationStatus.GRANTED,
        created_at=now,
        confirmation_reference="existing-confirmation",
        granted_at=now + timedelta(seconds=1),
    )
    cursor.fetchone.return_value = make_authorization_row(authorization)
    repository = MemoryAuthorizationRepository(
        connection_factory=lambda: connection
    )

    with pytest.raises(ValueError, match="pendente"):
        transition(repository, authorization)

    assert cursor.execute.call_count == 1
    assert "UPDATE" not in cursor.execute.call_args[0][0]
