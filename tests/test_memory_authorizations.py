from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
)
from elion.core.memory.models import _utc_now


@pytest.fixture
def base_data():
    return {
        "owner_id": uuid4(),
        "resource_id": uuid4(),
        "operation": AuthorizationOperation.SAVE,
        "created_at": _utc_now(),
    }


def test_creates_pending_authorization(base_data):
    authorization = MemoryAuthorization(**base_data)
    assert authorization.status == AuthorizationStatus.PENDING
    assert authorization.confirmation_reference is None


def test_generates_authorization_id(base_data):
    authorization = MemoryAuthorization(**base_data)
    assert authorization.authorization_id is not None


@pytest.mark.parametrize("field", ["owner_id", "resource_id", "authorization_id"])
def test_rejects_invalid_uuids(base_data, field):
    base_data[field] = "invalid"
    with pytest.raises(TypeError):
        MemoryAuthorization(**base_data)


def test_rejects_invalid_operation(base_data):
    base_data["operation"] = "save"
    with pytest.raises(TypeError):
        MemoryAuthorization(**base_data)


def test_rejects_invalid_status(base_data):
    base_data["status"] = "pending"
    with pytest.raises(TypeError):
        MemoryAuthorization(**base_data)


def test_rejects_empty_confirmation_reference(base_data):
    base_data["confirmation_reference"] = "   "
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_rejects_naive_created_at(base_data):
    base_data["created_at"] = datetime.now()
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_rejects_expiration_not_after_creation(base_data):
    now = _utc_now()
    base_data.update(created_at=now, expires_at=now)
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_rejects_expiration_before_grant(base_data):
    now = _utc_now()
    base_data.update(
        status=AuthorizationStatus.GRANTED,
        granted_at=now + timedelta(minutes=2),
        expires_at=now + timedelta(minutes=1),
        confirmation_reference="consent-event-001",
    )
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_pending_rejects_decision_timestamp(base_data):
    base_data["granted_at"] = _utc_now()
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_pending_rejects_confirmation_reference(base_data):
    base_data["confirmation_reference"] = "consent-event-001"

    with pytest.raises(
        ValueError,
        match="Uma autorização pendente não pode possuir referência de confirmação",
    ):
        MemoryAuthorization(**base_data)


def test_granted_requires_timestamp(base_data):
    base_data.update(
        status=AuthorizationStatus.GRANTED,
        confirmation_reference="consent-event-001",
    )
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_granted_requires_confirmation_reference(base_data):
    base_data.update(
        status=AuthorizationStatus.GRANTED,
        granted_at=_utc_now(),
    )
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_creates_granted_authorization(base_data):
    now = _utc_now()
    base_data.update(
        status=AuthorizationStatus.GRANTED,
        granted_at=now,
        confirmation_reference="consent-event-001",
    )
    authorization = MemoryAuthorization(**base_data)
    assert authorization.granted_at == now


def test_denied_requires_timestamp(base_data):
    base_data["status"] = AuthorizationStatus.DENIED
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_creates_denied_authorization(base_data):
    now = _utc_now()
    base_data.update(status=AuthorizationStatus.DENIED, denied_at=now)
    authorization = MemoryAuthorization(**base_data)
    assert authorization.denied_at == now


def test_revoked_requires_grant_and_revocation(base_data):
    base_data["status"] = AuthorizationStatus.REVOKED
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_creates_revoked_authorization(base_data):
    now = _utc_now()
    base_data.update(
        status=AuthorizationStatus.REVOKED,
        granted_at=now,
        revoked_at=now + timedelta(minutes=1),
        confirmation_reference="consent-event-001",
    )
    authorization = MemoryAuthorization(**base_data)
    assert authorization.status == AuthorizationStatus.REVOKED


def test_rejects_revocation_before_grant(base_data):
    now = _utc_now()
    base_data.update(
        status=AuthorizationStatus.REVOKED,
        granted_at=now + timedelta(minutes=1),
        revoked_at=now,
        confirmation_reference="consent-event-001",
    )
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_expired_requires_expiration_date(base_data):
    base_data["status"] = AuthorizationStatus.EXPIRED
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_creates_expired_authorization(base_data):
    base_data.update(
        status=AuthorizationStatus.EXPIRED,
        expires_at=_utc_now() + timedelta(minutes=1),
    )
    authorization = MemoryAuthorization(**base_data)
    assert authorization.status == AuthorizationStatus.EXPIRED


def test_decision_timestamp_cannot_precede_creation(base_data):
    now = _utc_now()
    base_data.update(
        status=AuthorizationStatus.DENIED,
        created_at=now,
        denied_at=now - timedelta(seconds=1),
    )
    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_authorization_is_immutable(base_data):
    authorization = MemoryAuthorization(**base_data)
    with pytest.raises(FrozenInstanceError):
        authorization.status = AuthorizationStatus.GRANTED


def test_rejects_none_created_at(base_data):
    base_data["created_at"] = None
    with pytest.raises(TypeError):
        MemoryAuthorization(**base_data)


def test_rejects_invalid_created_at_type(base_data):
    base_data["created_at"] = "2026-11-12"
    with pytest.raises(TypeError):
        MemoryAuthorization(**base_data)


def test_expired_pending_authorization_is_valid(base_data):
    now = _utc_now()
    base_data.update(
        created_at=now - timedelta(minutes=2),
        status=AuthorizationStatus.EXPIRED,
        expires_at=now - timedelta(minutes=1),
    )
    authorization = MemoryAuthorization(**base_data)
    assert authorization.status == AuthorizationStatus.EXPIRED
    assert authorization.granted_at is None


def test_expired_granted_authorization_is_valid(base_data):
    now = _utc_now()
    base_data.update(
        created_at=now - timedelta(minutes=10),
        status=AuthorizationStatus.EXPIRED,
        granted_at=now - timedelta(minutes=5),
        expires_at=now - timedelta(minutes=1),
        confirmation_reference="consent-event-002",
    )
    authorization = MemoryAuthorization(**base_data)
    assert authorization.status == AuthorizationStatus.EXPIRED
    assert authorization.granted_at is not None


def test_granted_authorization_can_be_past_expiration(base_data):
    now = _utc_now()
    base_data.update(
        created_at=now - timedelta(minutes=15),
        status=AuthorizationStatus.GRANTED,
        granted_at=now - timedelta(minutes=10),
        expires_at=now - timedelta(minutes=1),
        confirmation_reference="consent-event-003",
    )
    authorization = MemoryAuthorization(**base_data)
    assert authorization.status == AuthorizationStatus.GRANTED
    assert authorization.expires_at < now


def test_expired_rejects_denied_timestamp(base_data):
    now = _utc_now()
    base_data.update(
        created_at=now - timedelta(minutes=5),
        status=AuthorizationStatus.EXPIRED,
        expires_at=now - timedelta(minutes=1),
        denied_at=now - timedelta(minutes=2),
    )

    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_expired_rejects_revocation_timestamp(base_data):
    now = _utc_now()
    base_data.update(
        created_at=now - timedelta(minutes=10),
        status=AuthorizationStatus.EXPIRED,
        expires_at=now - timedelta(minutes=1),
        granted_at=now - timedelta(minutes=8),
        revoked_at=now - timedelta(minutes=2),
        confirmation_reference="consent-event-004",
    )

    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)


def test_expired_rejects_grant_without_confirmation(base_data):
    now = _utc_now()
    base_data.update(
        created_at=now - timedelta(minutes=10),
        status=AuthorizationStatus.EXPIRED,
        expires_at=now - timedelta(minutes=1),
        granted_at=now - timedelta(minutes=5),
    )

    with pytest.raises(ValueError):
        MemoryAuthorization(**base_data)
