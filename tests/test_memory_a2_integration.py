import os
from uuid import uuid4

import psycopg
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
from elion.core.memory.postgres_client import create_memory_backend_connection
from elion.core.memory.postgres_context import set_memory_backend_context
from elion.core.memory.proposals import MemoryProposalService
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion


def require_lab_urls():
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")
    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    if not os.getenv("ELION_MEMORY_DATABASE_URL"):
        pytest.skip("ELION_MEMORY_DATABASE_URL não configurada.")

    return admin_url


def insert_owners(admin_url, owner_ids):
    with psycopg.connect(admin_url) as connection:
        for owner_id in owner_ids:
            connection.execute(
                "INSERT INTO elion.elion_users (user_id) VALUES (%s)",
                (owner_id,),
            )


def cleanup_owners(admin_url, owner_ids):
    ids = list(owner_ids)
    with psycopg.connect(admin_url) as connection:
        connection.execute(
            """
            DELETE FROM elion.memory_version_sources
            WHERE owner_id = ANY(%s)
            """,
            (ids,),
        )
        connection.execute(
            "DELETE FROM elion.memory_authorizations WHERE owner_id = ANY(%s)",
            (ids,),
        )
        connection.execute(
            "DELETE FROM elion.memory_sources WHERE owner_id = ANY(%s)",
            (ids,),
        )
        connection.execute(
            "DELETE FROM elion.memory_versions WHERE owner_id = ANY(%s)",
            (ids,),
        )
        connection.execute(
            "DELETE FROM elion.memories WHERE owner_id = ANY(%s)",
            (ids,),
        )
        connection.execute(
            "DELETE FROM elion.elion_users WHERE user_id = ANY(%s)",
            (ids,),
        )


def assert_no_residue(admin_url, owner_ids):
    ids = list(owner_ids)
    with psycopg.connect(admin_url) as connection:
        for table in (
            "memory_version_sources",
            "memory_authorizations",
            "memory_sources",
            "memory_versions",
            "memories",
        ):
            count = connection.execute(
                f"SELECT COUNT(*) FROM elion.{table} WHERE owner_id = ANY(%s)",
                (ids,),
            ).fetchone()[0]
            assert count == 0, f"Resíduo em {table}: {count}"

        count = connection.execute(
            "SELECT COUNT(*) FROM elion.elion_users WHERE user_id = ANY(%s)",
            (ids,),
        ).fetchone()[0]
        assert count == 0, f"Resíduo em elion_users: {count}"


def make_source(owner_id):
    return MemorySource(
        owner_id=owner_id,
        source_type=SourceType.CONVERSATION,
        source_reference=f"a2-integration:{uuid4()}",
    )


def propose_memory(owner_id, content="Prefere respostas curtas."):
    repository = MemoryRepository()
    service = MemoryProposalService(repository=repository)
    source = make_source(owner_id)
    result = service.propose(
        owner_id=owner_id,
        content=content,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=SensitivityLevel.COMMON,
        source=source,
        confidence=0.95,
    )
    return result, source


def save_pending_authorization(
    owner_id,
    resource_id,
    operation=AuthorizationOperation.SAVE,
):
    repository = MemoryAuthorizationRepository()
    authorization = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=resource_id,
        operation=operation,
    )
    repository.save_authorization(authorization)
    return repository, authorization


def test_proposal_is_pending_and_not_listed_as_active():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        result, _ = propose_memory(owner_id)
        repository = MemoryRepository()

        loaded = repository.get_memory(result.memory_id, owner_id)
        assert loaded is not None
        memory, version, sources = loaded
        assert memory.status == MemoryStatus.PENDING
        assert version.version_id == result.version_id
        assert version.version_number == 1
        assert len(sources) == 1

        assert repository.list_active_memories(owner_id) == []

        with psycopg.connect(admin_url) as connection:
            row = connection.execute(
                """
                SELECT status
                FROM elion.memories
                WHERE memory_id = %s AND owner_id = %s
                """,
                (result.memory_id, owner_id),
            ).fetchone()
            version_count = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_versions
                WHERE memory_id = %s AND owner_id = %s
                """,
                (result.memory_id, owner_id),
            ).fetchone()[0]

        assert row == ("pending",)
        assert version_count == 1
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_credentials_is_rejected_without_saving():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        repository = MemoryRepository()
        service = MemoryProposalService(repository=repository)
        source = make_source(owner_id)

        with pytest.raises(ValueError, match="Credenciais"):
            service.propose(
                owner_id=owner_id,
                content="Conteúdo com credencial.",
                category=MemoryCategory.PREFERENCE,
                nature=InformationNature.EXPLICIT,
                sensitivity=SensitivityLevel.CREDENTIALS,
                source=source,
                confidence=0.95,
            )

        memory_id = uuid4()
        version_id = uuid4()
        with pytest.raises(ValueError, match="credentials"):
            repository.save_memory(
                Memory(
                    owner_id=owner_id,
                    memory_id=memory_id,
                    category=MemoryCategory.PREFERENCE,
                    nature=InformationNature.EXPLICIT,
                    sensitivity=SensitivityLevel.CREDENTIALS,
                    current_version_id=version_id,
                ),
                MemoryVersion(
                    memory_id=memory_id,
                    version_id=version_id,
                    version_number=1,
                    content="Conteúdo com credencial.",
                    confidence=0.95,
                    source_ids=(source.source_id,),
                ),
                [source],
            )

        with psycopg.connect(admin_url) as connection:
            counts = {}
            for table in (
                "memories",
                "memory_versions",
                "memory_sources",
                "memory_version_sources",
                "memory_authorizations",
            ):
                counts[table] = connection.execute(
                    f"SELECT COUNT(*) FROM elion.{table} WHERE owner_id = %s",
                    (owner_id,),
                ).fetchone()[0]

        assert counts == {
            "memories": 0,
            "memory_versions": 0,
            "memory_sources": 0,
            "memory_version_sources": 0,
            "memory_authorizations": 0,
        }
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_authorization_transitions_and_checks_in_real_postgres():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        repository = MemoryAuthorizationRepository()

        granted = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=uuid4(),
            operation=AuthorizationOperation.SAVE,
        )
        repository.save_authorization(granted)
        saved = repository.get_authorization(
            granted.authorization_id,
            owner_id,
        )
        assert saved is not None
        assert saved.status == AuthorizationStatus.PENDING

        granted_result = repository.grant_authorization(
            granted.authorization_id,
            owner_id,
            "confirmation-grant-1",
        )
        assert granted_result.status == AuthorizationStatus.GRANTED
        assert granted_result.confirmation_reference == "confirmation-grant-1"
        assert granted_result.granted_at is not None

        denied = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=uuid4(),
            operation=AuthorizationOperation.SAVE,
        )
        repository.save_authorization(denied)
        denied_result = repository.deny_authorization(
            denied.authorization_id,
            owner_id,
            "confirmation-deny-1",
        )
        assert denied_result.status == AuthorizationStatus.DENIED
        assert denied_result.confirmation_reference == "confirmation-deny-1"
        assert denied_result.denied_at is not None

        expired = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=uuid4(),
            operation=AuthorizationOperation.SAVE,
        )
        repository.save_authorization(expired)
        expired_result = repository.expire_authorization(
            expired.authorization_id,
            owner_id,
        )
        assert expired_result.status == AuthorizationStatus.EXPIRED
        assert expired_result.expires_at is not None

        invalid = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=uuid4(),
            operation=AuthorizationOperation.SAVE,
        )
        repository.save_authorization(invalid)

        with psycopg.connect(admin_url) as connection:
            rows = connection.execute(
                """
                SELECT authorization_id, status, confirmation_reference,
                       granted_at, denied_at, expires_at
                FROM elion.memory_authorizations
                WHERE owner_id = %s
                """,
                (owner_id,),
            ).fetchall()

        by_id = {row[0]: row for row in rows}
        assert by_id[granted.authorization_id][1] == "granted"
        assert by_id[granted.authorization_id][2] == "confirmation-grant-1"
        assert by_id[granted.authorization_id][3] is not None
        assert by_id[denied.authorization_id][1] == "denied"
        assert by_id[denied.authorization_id][4] is not None
        assert by_id[expired.authorization_id][1] == "expired"
        assert by_id[expired.authorization_id][5] is not None

        with pytest.raises(psycopg.errors.CheckViolation):
            with psycopg.connect(admin_url) as connection:
                connection.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = 'granted'
                    WHERE authorization_id = %s
                    """,
                    (invalid.authorization_id,),
                )

        with psycopg.connect(admin_url) as connection:
            status = connection.execute(
                """
                SELECT status
                FROM elion.memory_authorizations
                WHERE authorization_id = %s
                """,
                (invalid.authorization_id,),
            ).fetchone()[0]
        assert status == "pending"
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_authorization_isolation_by_owner_in_real_postgres():
    admin_url = require_lab_urls()
    owner_a = uuid4()
    owner_b = uuid4()

    try:
        insert_owners(admin_url, [owner_a, owner_b])
        repository, authorization = save_pending_authorization(
            owner_a,
            uuid4(),
        )

        assert repository.get_authorization(
            authorization.authorization_id,
            owner_b,
        ) is None

        with pytest.raises(ValueError, match="não encontrada"):
            repository.grant_authorization(
                authorization.authorization_id,
                owner_b,
                "confirmation-other-owner",
            )

        with pytest.raises(ValueError, match="não encontrada"):
            repository.deny_authorization(
                authorization.authorization_id,
                owner_b,
                "confirmation-other-owner",
            )

        with pytest.raises(ValueError, match="não encontrada"):
            repository.expire_authorization(
                authorization.authorization_id,
                owner_b,
            )

        with psycopg.connect(admin_url) as connection:
            status = connection.execute(
                """
                SELECT status
                FROM elion.memory_authorizations
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            ).fetchone()[0]
        assert status == "pending"
    finally:
        cleanup_owners(admin_url, [owner_a, owner_b])
        assert_no_residue(admin_url, [owner_a, owner_b])


def test_activate_memory_with_granted_authorization():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            proposal.memory_id,
        )
        repository.grant_authorization(
            authorization.authorization_id,
            owner_id,
            "confirmation-activate-1",
        )

        memory_repository = MemoryRepository()
        memory_repository.activate_memory(
            proposal.memory_id,
            owner_id,
            authorization.authorization_id,
        )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.ACTIVE

        active = memory_repository.list_active_memories(owner_id)
        assert [memory.memory_id for memory, _ in active] == [
            proposal.memory_id
        ]
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_activate_memory_rejects_authorization_from_another_owner():
    admin_url = require_lab_urls()
    owner_a = uuid4()
    owner_b = uuid4()

    try:
        insert_owners(admin_url, [owner_a, owner_b])
        proposal, _ = propose_memory(owner_a)
        repository, authorization = save_pending_authorization(
            owner_b,
            proposal.memory_id,
        )
        repository.grant_authorization(
            authorization.authorization_id,
            owner_b,
            "confirmation-other-owner",
        )

        memory_repository = MemoryRepository()
        with pytest.raises(ValueError, match="Autorização não encontrada"):
            memory_repository.activate_memory(
                proposal.memory_id,
                owner_a,
                authorization.authorization_id,
            )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_a)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.PENDING
        assert memory_repository.list_active_memories(owner_a) == []
    finally:
        cleanup_owners(admin_url, [owner_a, owner_b])
        assert_no_residue(admin_url, [owner_a, owner_b])


def test_activate_memory_rejects_authorization_for_different_resource():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            uuid4(),
        )
        repository.grant_authorization(
            authorization.authorization_id,
            owner_id,
            "confirmation-wrong-resource",
        )

        memory_repository = MemoryRepository()
        with pytest.raises(ValueError, match="pertence"):
            memory_repository.activate_memory(
                proposal.memory_id,
                owner_id,
                authorization.authorization_id,
            )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.PENDING
        assert memory_repository.list_active_memories(owner_id) == []
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_activate_memory_rejects_authorization_for_different_operation():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            proposal.memory_id,
            operation=AuthorizationOperation.DELETE,
        )
        repository.grant_authorization(
            authorization.authorization_id,
            owner_id,
            "confirmation-wrong-operation",
        )

        memory_repository = MemoryRepository()
        with pytest.raises(ValueError, match="operaçã"):
            memory_repository.activate_memory(
                proposal.memory_id,
                owner_id,
                authorization.authorization_id,
            )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.PENDING
        assert memory_repository.list_active_memories(owner_id) == []
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_activate_memory_rejects_blank_confirmation_reference():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            proposal.memory_id,
        )

        with pytest.raises(ValueError, match="confirmation_reference"):
            repository.grant_authorization(
                authorization.authorization_id,
                owner_id,
                "   ",
            )

        with psycopg.connect(admin_url) as connection:
            status = connection.execute(
                """
                SELECT status
                FROM elion.memory_authorizations
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            ).fetchone()[0]
        assert status == "pending"

        memory_repository = MemoryRepository()
        with pytest.raises(ValueError, match="concedida"):
            memory_repository.activate_memory(
                proposal.memory_id,
                owner_id,
                authorization.authorization_id,
            )

        with pytest.raises(psycopg.errors.CheckViolation):
            with psycopg.connect(admin_url) as connection:
                connection.execute(
                    """
                    UPDATE elion.memory_authorizations
                    SET status = 'granted',
                        granted_at = now(),
                        confirmation_reference = '   '
                    WHERE authorization_id = %s
                    """,
                    (authorization.authorization_id,),
                )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.PENDING
        assert memory_repository.list_active_memories(owner_id) == []
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_activate_memory_rejects_expired_granted_authorization():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            proposal.memory_id,
        )
        repository.grant_authorization(
            authorization.authorization_id,
            owner_id,
            "confirmation-expired",
        )

        with psycopg.connect(admin_url) as connection:
            connection.execute(
                """
                UPDATE elion.memory_authorizations
                SET created_at = now() - interval '3 days',
                    granted_at = now() - interval '2 days',
                    expires_at = now() - interval '1 day'
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            )

        memory_repository = MemoryRepository()
        with pytest.raises(ValueError, match="expirada"):
            memory_repository.activate_memory(
                proposal.memory_id,
                owner_id,
                authorization.authorization_id,
            )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.PENDING
        assert memory_repository.list_active_memories(owner_id) == []
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_denied_authorization_archives_memory():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            proposal.memory_id,
        )
        repository.deny_authorization(
            authorization.authorization_id,
            owner_id,
            "confirmation-deny-archive",
        )

        memory_repository = MemoryRepository()
        memory_repository.archive_memory(
            proposal.memory_id,
            owner_id,
            authorization.authorization_id,
        )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.ARCHIVED
        assert memory_repository.list_active_memories(owner_id) == []
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_expired_authorization_expires_memory():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        proposal, _ = propose_memory(owner_id)
        repository, authorization = save_pending_authorization(
            owner_id,
            proposal.memory_id,
        )
        repository.expire_authorization(
            authorization.authorization_id,
            owner_id,
        )

        memory_repository = MemoryRepository()
        memory_repository.expire_memory(
            proposal.memory_id,
            owner_id,
            authorization.authorization_id,
        )

        loaded = memory_repository.get_memory(proposal.memory_id, owner_id)
        assert loaded is not None
        assert loaded[0].status == MemoryStatus.EXPIRED
        assert memory_repository.list_active_memories(owner_id) == []
    finally:
        cleanup_owners(admin_url, [owner_id])
        assert_no_residue(admin_url, [owner_id])


def test_memory_authorizations_rls_blocks_other_owner():
    admin_url = require_lab_urls()
    owner_a = uuid4()
    owner_b = uuid4()

    try:
        insert_owners(admin_url, [owner_a, owner_b])
        _, authorization = save_pending_authorization(owner_a, uuid4())

        with create_memory_backend_connection() as connection:
            set_memory_backend_context(connection, owner_b)
            visible = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_authorizations
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            ).fetchone()[0]
            updated = connection.execute(
                """
                UPDATE elion.memory_authorizations
                SET status = 'denied',
                    denied_at = now()
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            ).rowcount

        assert visible == 0
        assert updated == 0

        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            with create_memory_backend_connection() as connection:
                set_memory_backend_context(connection, owner_b)
                connection.execute(
                    """
                    INSERT INTO elion.memory_authorizations (
                        owner_id,
                        resource_id,
                        operation
                    ) VALUES (%s, %s, 'save')
                    """,
                    (owner_a, uuid4()),
                )

        with create_memory_backend_connection() as connection:
            set_memory_backend_context(connection, owner_a)
            visible_own = connection.execute(
                """
                SELECT COUNT(*)
                FROM elion.memory_authorizations
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            ).fetchone()[0]
        assert visible_own == 1

        with psycopg.connect(admin_url) as connection:
            status = connection.execute(
                """
                SELECT status
                FROM elion.memory_authorizations
                WHERE authorization_id = %s
                """,
                (authorization.authorization_id,),
            ).fetchone()[0]
        assert status == "pending"
    finally:
        cleanup_owners(admin_url, [owner_a, owner_b])
        assert_no_residue(admin_url, [owner_a, owner_b])
