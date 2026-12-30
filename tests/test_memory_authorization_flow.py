from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)
from elion.core.memory.authorizations import MemoryAuthorization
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
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion


class FakeCursor:
    def __init__(self, database):
        self.database = database
        self.rowcount = 0
        self._result = None
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=()):
        self.database.execute(self, sql, params)

    def fetchone(self):
        return self._result

    def fetchall(self):
        return list(self._rows)


class FakeConnection:
    def __init__(self, database):
        self.database = database
        self.commits = 0
        self.rollbacks = 0

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        if exc_type is None:
            self.commits += 1
        else:
            self.rollbacks += 1
        return False

    def execute(self, sql, params=None):
        return None

    def cursor(self):
        return FakeCursor(self.database)


class FakeDatabase:
    def __init__(self):
        self.memories = {}
        self.versions = {}
        self.sources = {}
        self.version_sources = []
        self.authorizations = {}
        self.connections = []
        self.fail_on_sql = None

    def connection_factory(self):
        connection = FakeConnection(self)
        self.connections.append(connection)
        return connection

    def insert_authorization(self, authorization):
        self.authorizations[authorization.authorization_id] = {
            "authorization_id": authorization.authorization_id,
            "owner_id": authorization.owner_id,
            "resource_id": authorization.resource_id,
            "operation": authorization.operation.value,
            "status": authorization.status.value,
            "confirmation_reference": authorization.confirmation_reference,
            "created_at": authorization.created_at,
            "granted_at": authorization.granted_at,
            "denied_at": authorization.denied_at,
            "revoked_at": authorization.revoked_at,
            "expires_at": authorization.expires_at,
            "target_version_id": authorization.target_version_id,
        }

    def execute(self, cursor, sql, params):
        normalized = " ".join(sql.split())
        cursor.rowcount = 0
        cursor._result = None
        cursor._rows = []

        if self.fail_on_sql and self.fail_on_sql in normalized:
            raise RuntimeError("Falha simulada no banco de teste.")

        if "INSERT INTO elion.memories" in normalized:
            (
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
                valid_until,
            ) = params
            self.memories[memory_id] = {
                "memory_id": memory_id,
                "owner_id": owner_id,
                "category": category,
                "nature": nature,
                "sensitivity": sensitivity,
                "status": status,
                "current_version_id": current_version_id,
                "created_at": created_at,
                "updated_at": updated_at,
                "valid_from": valid_from,
                "valid_until": valid_until,
            }
            cursor.rowcount = 1
            return

        if "INSERT INTO elion.memory_versions" in normalized:
            (
                version_id,
                memory_id,
                owner_id,
                version_number,
                content,
                confidence,
                previous_version_id,
                created_at,
            ) = params
            self.versions[version_id] = {
                "version_id": version_id,
                "memory_id": memory_id,
                "owner_id": owner_id,
                "version_number": version_number,
                "content": content,
                "confidence": confidence,
                "previous_version_id": previous_version_id,
                "created_at": created_at,
            }
            cursor.rowcount = 1
            return

        if "INSERT INTO elion.memory_sources" in normalized:
            (
                source_id,
                owner_id,
                source_type,
                source_reference,
                description,
                created_at,
            ) = params
            if (
                "ON CONFLICT (source_id) DO NOTHING" in normalized
                and source_id in self.sources
            ):
                return
            self.sources[source_id] = {
                "source_id": source_id,
                "owner_id": owner_id,
                "source_type": source_type,
                "source_reference": source_reference,
                "description": description,
                "created_at": created_at,
            }
            cursor.rowcount = 1
            return

        if "INSERT INTO elion.memory_version_sources" in normalized:
            owner_id, memory_id, version_id, source_id = params
            self.version_sources.append(
                {
                    "owner_id": owner_id,
                    "memory_id": memory_id,
                    "version_id": version_id,
                    "source_id": source_id,
                }
            )
            cursor.rowcount = 1
            return

        if "INSERT INTO elion.memory_authorizations" in normalized:
            (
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
                target_version_id,
            ) = params
            self.authorizations[authorization_id] = {
                "authorization_id": authorization_id,
                "owner_id": owner_id,
                "resource_id": resource_id,
                "operation": operation,
                "status": status,
                "confirmation_reference": confirmation_reference,
                "created_at": created_at,
                "granted_at": granted_at,
                "denied_at": denied_at,
                "revoked_at": revoked_at,
                "expires_at": expires_at,
                "target_version_id": target_version_id,
            }
            cursor.rowcount = 1
            return

        if "FROM elion.memory_authorizations" in normalized:
            authorization_id, owner_id = params
            authorization = self.authorizations.get(authorization_id)
            if (
                authorization is None
                or authorization["owner_id"] != owner_id
            ):
                cursor._result = None
                return

            if "SELECT authorization_id, owner_id, resource_id" in normalized:
                cursor._result = (
                    authorization["authorization_id"],
                    authorization["owner_id"],
                    authorization["resource_id"],
                    authorization["operation"],
                    authorization["status"],
                    authorization["confirmation_reference"],
                    authorization["expires_at"],
                    authorization["target_version_id"],
                )
            else:
                cursor._result = (
                    authorization["owner_id"],
                    authorization["resource_id"],
                    authorization["operation"],
                    authorization["authorization_id"],
                    authorization["status"],
                    authorization["confirmation_reference"],
                    authorization["created_at"],
                    authorization["granted_at"],
                    authorization["denied_at"],
                    authorization["revoked_at"],
                    authorization["expires_at"],
                    authorization["target_version_id"],
                )
            return

        if "UPDATE elion.memory_authorizations" in normalized:
            if "granted_at = %s" in normalized:
                (
                    status,
                    reference,
                    target_version_id,
                    granted_at,
                    auth_id,
                    owner_id,
                ) = params
                changes = {
                    "status": status,
                    "confirmation_reference": reference,
                    "target_version_id": target_version_id,
                    "granted_at": granted_at,
                }
            elif "denied_at = %s" in normalized:
                status, reference, denied_at, auth_id, owner_id = params
                changes = {
                    "status": status,
                    "confirmation_reference": reference,
                    "denied_at": denied_at,
                }
            else:
                status, expires_at, auth_id, owner_id = params
                changes = {
                    "status": status,
                    "expires_at": expires_at,
                }

            authorization = self.authorizations.get(auth_id)
            if (
                authorization is not None
                and authorization["owner_id"] == owner_id
                and authorization["status"] == "pending"
            ):
                authorization.update(changes)
                cursor.rowcount = 1
            return

        if "SELECT current_version_id, status FROM elion.memories" in normalized:
            memory_id, owner_id = params
            memory = self.memories.get(memory_id)
            if memory is None or memory["owner_id"] != owner_id:
                cursor._result = None
            else:
                cursor._result = (
                    memory["current_version_id"],
                    memory["status"],
                )
            return

        if "SELECT version_number FROM elion.memory_versions" in normalized:
            memory_id, version_id = params
            version = self.versions.get(version_id)
            if version is None or version["memory_id"] != memory_id:
                cursor._result = None
            else:
                cursor._result = (version["version_number"],)
            return

        if (
            "SELECT owner_id, source_type, source_reference, description "
            "FROM elion.memory_sources"
        ) in normalized:
            (source_id,) = params
            source = self.sources.get(source_id)
            if source is None:
                cursor._result = None
            else:
                cursor._result = (
                    source["owner_id"],
                    source["source_type"],
                    source["source_reference"],
                    source["description"],
                )
            return

        if "SELECT memory_id, owner_id, status, current_version_id FROM elion.memories" in normalized:
            memory_id, owner_id = params
            memory = self.memories.get(memory_id)
            if memory is None or memory["owner_id"] != owner_id:
                cursor._result = None
            else:
                cursor._result = (
                    memory["memory_id"],
                    memory["owner_id"],
                    memory["status"],
                    memory["current_version_id"],
                )
            return

        if "SELECT memory_id, owner_id, status FROM elion.memories" in normalized:
            memory_id, owner_id = params
            memory = self.memories.get(memory_id)
            if memory is None or memory["owner_id"] != owner_id:
                cursor._result = None
            else:
                cursor._result = (
                    memory["memory_id"],
                    memory["owner_id"],
                    memory["status"],
                )
            return

        if "UPDATE elion.memories" in normalized and "SET status = %s" in normalized:
            status, memory_id, owner_id = params
            memory = self.memories.get(memory_id)
            if (
                memory is not None
                and memory["owner_id"] == owner_id
                and memory["status"] == "pending"
            ):
                memory["status"] = status
                memory["updated_at"] = datetime.now(timezone.utc)
                cursor.rowcount = 1
            return

        if (
            "UPDATE elion.memories" in normalized
            and "SET current_version_id = %s" in normalized
        ):
            assert "AND status = 'pending'" in normalized
            current_version_id, memory_id, owner_id = params
            memory = self.memories.get(memory_id)
            if (
                memory is not None
                and memory["owner_id"] == owner_id
                and memory["status"] == "pending"
            ):
                memory["current_version_id"] = current_version_id
                memory["updated_at"] = datetime.now(timezone.utc)
                cursor.rowcount = 1
            return

        if "LEFT JOIN elion.memory_version_sources vs" in normalized:
            (owner_id,) = params
            rows = []
            for memory in self.memories.values():
                if memory["owner_id"] != owner_id:
                    continue
                if memory["status"] != "active":
                    continue
                if memory["sensitivity"] == "credentials":
                    continue

                version = self.versions.get(memory["current_version_id"])
                if version is None:
                    continue

                source_ids = [
                    link["source_id"]
                    for link in self.version_sources
                    if link["memory_id"] == memory["memory_id"]
                    and link["version_id"] == version["version_id"]
                    and link["owner_id"] == memory["owner_id"]
                ]
                if not source_ids:
                    source_ids = [None]

                for source_id in source_ids:
                    rows.append(
                        (
                            memory["memory_id"],
                            memory["owner_id"],
                            memory["category"],
                            memory["nature"],
                            memory["sensitivity"],
                            memory["status"],
                            memory["current_version_id"],
                            memory["created_at"],
                            memory["updated_at"],
                            memory["valid_from"],
                            memory["valid_until"],
                            version["version_id"],
                            version["memory_id"],
                            version["version_number"],
                            version["content"],
                            version["confidence"],
                            version["previous_version_id"],
                            version["created_at"],
                            source_id,
                        )
                    )

            rows.sort(
                key=lambda row: (
                    -row[8].timestamp(),
                    str(row[0]),
                    str(row[18]),
                )
            )
            cursor._rows = rows
            return

        raise AssertionError(
            f"SQL não suportado no dublê de teste: {normalized}"
        )


def make_proposal(owner_id, content="Prefere respostas curtas."):
    source = MemorySource(
        owner_id=owner_id,
        source_type=SourceType.USER_INSTRUCTION,
        source_reference="flow-test",
        source_id=uuid4(),
    )
    memory_id = uuid4()
    version_id = uuid4()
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
        source_ids=(source.source_id,),
    )
    return memory, version, source


def make_stored_authorization(
    owner_id,
    memory_id,
    status,
    *,
    resource_id=None,
    operation=AuthorizationOperation.SAVE,
    confirmation_reference="owner-confirmation",
    expires_at=None,
    target_version_id=None,
):
    now = datetime.now(timezone.utc)
    created_at = now - timedelta(days=10)
    kwargs = {}
    if status == AuthorizationStatus.GRANTED:
        kwargs["granted_at"] = created_at + timedelta(seconds=1)
    elif status == AuthorizationStatus.DENIED:
        kwargs["denied_at"] = created_at + timedelta(seconds=1)
    elif status == AuthorizationStatus.EXPIRED:
        kwargs["expires_at"] = expires_at or (
            created_at + timedelta(seconds=1)
        )
        expires_at = None
    if status != AuthorizationStatus.EXPIRED and expires_at is not None:
        kwargs["expires_at"] = expires_at

    return MemoryAuthorization(
        owner_id=owner_id,
        resource_id=resource_id or memory_id,
        operation=operation,
        status=status,
        confirmation_reference=confirmation_reference,
        target_version_id=target_version_id,
        created_at=created_at,
        **kwargs,
    )


def test_pending_memory_active_only_after_granted_authorization():
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    authorization_repository = MemoryAuthorizationRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    memory, version, source = make_proposal(owner_id)

    repository.save_memory(memory, version, [source])
    assert repository.list_active_memories(owner_id) == []

    authorization = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory.memory_id,
        operation=AuthorizationOperation.SAVE,
    )
    authorization_repository.save_authorization(authorization)
    granted = authorization_repository.grant_authorization(
        authorization.authorization_id,
        owner_id,
        "owner-confirmation",
        target_version_id=version.version_id,
    )
    assert granted.status == AuthorizationStatus.GRANTED

    repository.activate_memory(
        memory.memory_id,
        owner_id,
        authorization.authorization_id,
    )

    active = repository.list_active_memories(owner_id)
    assert len(active) == 1
    loaded_memory, loaded_version = active[0]
    assert loaded_memory.memory_id == memory.memory_id
    assert loaded_memory.status == MemoryStatus.ACTIVE
    assert loaded_version.content == version.content
    assert database.memories[memory.memory_id]["status"] == "active"


@pytest.mark.parametrize(
    "case, match",
    [
        ("other_owner", "Autorização não encontrada"),
        ("different_resource", "pertencer à memória"),
        ("different_operation", "operação save"),
        ("blank_reference", "referência de confirmação"),
        ("expired_authorization", "expirada"),
        ("denied_authorization", "concedida"),
        ("memory_not_pending", "pendente"),
    ],
)
def test_activation_requires_matching_granted_authorization(case, match):
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    memory, version, source = make_proposal(owner_id)
    repository.save_memory(memory, version, [source])

    auth_owner = owner_id
    resource_id = memory.memory_id
    operation = AuthorizationOperation.SAVE
    expires_at = None
    status = AuthorizationStatus.GRANTED

    if case == "other_owner":
        auth_owner = uuid4()
    elif case == "different_resource":
        resource_id = uuid4()
    elif case == "different_operation":
        operation = AuthorizationOperation.DELETE
    elif case == "expired_authorization":
        expires_at = datetime.now(timezone.utc) - timedelta(days=1)
    elif case == "denied_authorization":
        status = AuthorizationStatus.DENIED
    elif case == "memory_not_pending":
        database.memories[memory.memory_id]["status"] = "archived"

    authorization = make_stored_authorization(
        auth_owner,
        memory.memory_id,
        status,
        resource_id=resource_id,
        operation=operation,
        expires_at=expires_at,
        target_version_id=version.version_id,
    )
    database.insert_authorization(authorization)

    if case == "blank_reference":
        database.authorizations[authorization.authorization_id][
            "confirmation_reference"
        ] = "   "

    with pytest.raises(ValueError, match=match):
        repository.activate_memory(
            memory.memory_id,
            owner_id,
            authorization.authorization_id,
        )

    expected_status = (
        "archived" if case == "memory_not_pending" else "pending"
    )
    assert database.memories[memory.memory_id]["status"] == expected_status
    assert repository.list_active_memories(owner_id) == []


def test_denied_authorization_archives_pending_memory_and_hides_it():
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    authorization_repository = MemoryAuthorizationRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    memory, version, source = make_proposal(owner_id)
    repository.save_memory(memory, version, [source])

    authorization = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory.memory_id,
        operation=AuthorizationOperation.SAVE,
    )
    authorization_repository.save_authorization(authorization)
    denied = authorization_repository.deny_authorization(
        authorization.authorization_id,
        owner_id,
        "owner-confirmation",
    )
    assert denied.status == AuthorizationStatus.DENIED

    with pytest.raises(ValueError, match="concedida"):
        repository.activate_memory(
            memory.memory_id,
            owner_id,
            authorization.authorization_id,
        )
    assert database.memories[memory.memory_id]["status"] == "pending"

    repository.archive_memory(
        memory.memory_id,
        owner_id,
        authorization.authorization_id,
    )

    assert database.memories[memory.memory_id]["status"] == "archived"
    assert repository.list_active_memories(owner_id) == []


def test_expired_authorization_expires_pending_memory_and_hides_it():
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    authorization_repository = MemoryAuthorizationRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    memory, version, source = make_proposal(owner_id)
    repository.save_memory(memory, version, [source])

    authorization = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory.memory_id,
        operation=AuthorizationOperation.SAVE,
    )
    authorization_repository.save_authorization(authorization)
    expired = authorization_repository.expire_authorization(
        authorization.authorization_id,
        owner_id,
    )
    assert expired.status == AuthorizationStatus.EXPIRED

    repository.expire_memory(
        memory.memory_id,
        owner_id,
        authorization.authorization_id,
    )

    assert database.memories[memory.memory_id]["status"] == "expired"
    assert repository.list_active_memories(owner_id) == []


@pytest.mark.parametrize(
    "method_name, authorization_status",
    [
        ("activate_memory", AuthorizationStatus.GRANTED),
        ("archive_memory", AuthorizationStatus.DENIED),
        ("expire_memory", AuthorizationStatus.EXPIRED),
    ],
)
def test_another_owner_cannot_change_proposal(
    method_name,
    authorization_status,
):
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    other_owner_id = uuid4()
    memory, version, source = make_proposal(owner_id)
    repository.save_memory(memory, version, [source])

    authorization = make_stored_authorization(
        owner_id,
        memory.memory_id,
        authorization_status,
    )
    database.insert_authorization(authorization)

    with pytest.raises(ValueError, match="Memória não encontrada"):
        getattr(repository, method_name)(
            memory.memory_id,
            other_owner_id,
            authorization.authorization_id,
        )

    assert database.memories[memory.memory_id]["status"] == "pending"


def test_failure_during_activation_does_not_leave_memory_active():
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    memory, version, source = make_proposal(owner_id)
    repository.save_memory(memory, version, [source])

    authorization = make_stored_authorization(
        owner_id,
        memory.memory_id,
        AuthorizationStatus.GRANTED,
        target_version_id=version.version_id,
    )
    database.insert_authorization(authorization)
    database.fail_on_sql = "UPDATE elion.memories"

    with pytest.raises(RuntimeError, match="Falha simulada no banco"):
        repository.activate_memory(
            memory.memory_id,
            owner_id,
            authorization.authorization_id,
        )

    failed_connection = database.connections[-1]
    assert failed_connection.rollbacks == 1
    assert failed_connection.commits == 0
    assert database.memories[memory.memory_id]["status"] == "pending"
    assert repository.list_active_memories(owner_id) == []


def test_active_memory_rejects_add_version_and_preserves_consented_content():
    database = FakeDatabase()
    repository = MemoryRepository(
        connection_factory=database.connection_factory
    )
    authorization_repository = MemoryAuthorizationRepository(
        connection_factory=database.connection_factory
    )
    owner_id = uuid4()
    memory, version_1, source = make_proposal(
        owner_id,
        content="Prefere respostas curtas.",
    )
    repository.save_memory(memory, version_1, [source])

    version_2 = MemoryVersion(
        memory_id=memory.memory_id,
        version_id=uuid4(),
        version_number=2,
        content="Prefere respostas curtas e objetivas.",
        confidence=0.98,
        previous_version_id=version_1.version_id,
        source_ids=(source.source_id,),
    )
    repository.add_version(memory.memory_id, owner_id, version_2, [source])
    assert database.memories[memory.memory_id]["current_version_id"] == (
        version_2.version_id
    )
    assert repository.list_active_memories(owner_id) == []

    authorization = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory.memory_id,
        operation=AuthorizationOperation.SAVE,
    )
    authorization_repository.save_authorization(authorization)
    authorization_repository.grant_authorization(
        authorization.authorization_id,
        owner_id,
        "owner-confirmation",
        target_version_id=version_2.version_id,
    )
    repository.activate_memory(
        memory.memory_id,
        owner_id,
        authorization.authorization_id,
    )

    active = repository.list_active_memories(owner_id)
    assert len(active) == 1
    assert active[0][1].version_id == version_2.version_id
    assert active[0][1].content == "Prefere respostas curtas e objetivas."

    version_3 = MemoryVersion(
        memory_id=memory.memory_id,
        version_id=uuid4(),
        version_number=3,
        content="Texto injetado sem autorização.",
        confidence=0.99,
        previous_version_id=version_2.version_id,
        source_ids=(source.source_id,),
    )
    with pytest.raises(ValueError, match="pendente"):
        repository.add_version(memory.memory_id, owner_id, version_3, [source])

    failed_connection = database.connections[-1]
    assert failed_connection.rollbacks == 1
    assert failed_connection.commits == 0
    assert version_3.version_id not in database.versions
    assert database.memories[memory.memory_id]["current_version_id"] == (
        version_2.version_id
    )
    assert database.memories[memory.memory_id]["status"] == "active"

    active_after = repository.list_active_memories(owner_id)
    assert len(active_after) == 1
    assert active_after[0][1].version_id == version_2.version_id
    assert active_after[0][1].content == version_2.content
