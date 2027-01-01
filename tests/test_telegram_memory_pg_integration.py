import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

if not os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL") or not os.getenv(
    "ELION_MEMORY_DATABASE_URL"
):
    pytest.skip(
        "ELION_OPERATIONAL_TEST_ADMIN_URL ou ELION_MEMORY_DATABASE_URL não configurada.",
        allow_module_level=True,
    )

import psycopg

from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)
from elion.core.memory.authorizations import MemoryAuthorization
from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
    MemoryStatus,
    SensitivityLevel,
)
from elion.core.memory.postgres_client import create_memory_backend_connection
from elion.core.memory.postgres_context import set_memory_backend_context
from elion.core.memory.proposals import MemoryProposalService
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.versions import MemoryVersion
from elion.interfaces.telegram_memory import (
    SENSITIVE_REVALIDATION_DAYS,
    TelegramMemoryCommands,
    short_memory_id,
)
from test_memory_a2_integration import (
    cleanup_and_check_residue,
    insert_owners,
    require_lab_urls,
)


def _make_real_commands() -> tuple[
    TelegramMemoryCommands,
    MemoryRepository,
    MemoryAuthorizationRepository,
]:
    memory_repo = MemoryRepository()
    auth_repo = MemoryAuthorizationRepository()
    proposal_service = MemoryProposalService(repository=memory_repo)
    commands = TelegramMemoryCommands(
        memory_repository=memory_repo,
        authorization_repository=auth_repo,
        proposal_service=proposal_service,
    )
    return commands, memory_repo, auth_repo


def _latest_memory_for_owner(admin_url: str, owner_id):
    with psycopg.connect(admin_url) as connection:
        row = connection.execute(
            """
            SELECT memory_id, current_version_id, status, sensitivity, valid_until
            FROM elion.memories
            WHERE owner_id = %s
            ORDER BY created_at DESC, memory_id
            LIMIT 1
            """,
            (owner_id,),
        ).fetchone()
    assert row is not None
    return row


def _latest_auth_for_memory(admin_url: str, owner_id, memory_id):
    with psycopg.connect(admin_url) as connection:
        row = connection.execute(
            """
            SELECT authorization_id, status, target_version_id,
                   confirmation_reference, expires_at
            FROM elion.memory_authorizations
            WHERE owner_id = %s
              AND resource_id = %s
              AND operation = 'save'
            ORDER BY created_at DESC, authorization_id
            LIMIT 1
            """,
            (owner_id, memory_id),
        ).fetchone()
    assert row is not None
    return row


def test_remember_creates_pending_memory_and_bound_authorization():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        commands, memory_repo, _ = _make_real_commands()

        before_propose = datetime.now(timezone.utc)
        reply = commands.handle_propose(
            owner_id,
            "Prefere respostas objetivas em português.",
            telegram_user_id=1001,
        )
        after_propose = datetime.now(timezone.utc)

        memory_id, current_version_id, status, sensitivity, _ = (
            _latest_memory_for_owner(admin_url, owner_id)
        )
        _, auth_status, target_version_id, _, expires_at = (
            _latest_auth_for_memory(admin_url, owner_id, memory_id)
        )
        assert status == MemoryStatus.PENDING.value
        assert sensitivity == SensitivityLevel.COMMON.value
        assert auth_status == AuthorizationStatus.PENDING.value
        assert target_version_id == current_version_id
        assert expires_at is not None
        assert (
            before_propose + timedelta(hours=23)
            <= expires_at
            <= after_propose + timedelta(hours=25)
        )
        assert short_memory_id(memory_id) in reply
        assert memory_repo.list_active_memories(owner_id) == []
    finally:
        cleanup_and_check_residue(admin_url, [owner_id])


def test_restart_instance_confirms_and_isolates_between_owners():
    admin_url = require_lab_urls()
    owner_a = uuid4()
    owner_b = uuid4()

    try:
        insert_owners(admin_url, [owner_a, owner_b])
        commands, memory_repo, _ = _make_real_commands()

        commands.handle_propose(
            owner_a,
            "Memória exclusiva do proprietário A.",
            telegram_user_id=1001,
        )
        memory_id, version_id, _, _, _ = _latest_memory_for_owner(admin_url, owner_a)
        sid = short_memory_id(memory_id)

        # Nova instância sem estado em memória simulando reinício do bot.
        restarted, _, _ = _make_real_commands()
        reply = restarted.handle_confirm(
            owner_a,
            sid,
            telegram_user_id=1001,
            message_id=10,
        )
        assert "ativada" in reply

        active_a = memory_repo.list_active_memories(owner_a)
        assert len(active_a) == 1
        assert active_a[0][0].memory_id == memory_id
        assert active_a[0][0].current_version_id == version_id
        assert memory_repo.list_active_memories(owner_b) == []
        assert "não tem memórias ativas" in restarted.handle_list(owner_b, "")
        assert "Não encontrei uma memória ativa" in restarted.handle_revoke(
            owner_b,
            sid,
            telegram_user_id=1002,
            message_id=11,
        )
        # Releitura no banco após as tentativas do dono B.
        assert _latest_memory_for_owner(admin_url, owner_a)[2] == "active"
    finally:
        cleanup_and_check_residue(admin_url, [owner_a, owner_b])


def test_version_change_before_confirm_requires_redisplay_and_new_confirmation():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        commands, memory_repo, _ = _make_real_commands()

        commands.handle_propose(
            owner_id,
            "Versão inicial exibida.",
            telegram_user_id=1001,
        )
        memory_id, v1_id, _, _, _ = _latest_memory_for_owner(admin_url, owner_id)
        sid = short_memory_id(memory_id)
        loaded = memory_repo.get_memory(memory_id, owner_id)
        assert loaded is not None
        source_ids = loaded[1].source_ids

        version_2 = MemoryVersion(
            memory_id=memory_id,
            version_number=2,
            content="Versão alterada antes da confirmação.",
            confidence=0.95,
            source_ids=source_ids,
            previous_version_id=v1_id,
        )
        memory_repo.add_version(memory_id, owner_id, version_2, loaded[2])
        v2_id = version_2.version_id
        assert v2_id != v1_id

        restarted, _, _ = _make_real_commands()
        first_reply = restarted.handle_confirm_reply(
            owner_id,
            sid,
            telegram_user_id=1001,
            message_id=20,
        )
        assert "mudou desde a última exibição" in first_reply.text
        assert "Versão alterada antes da confirmação." in first_reply.text
        assert first_reply.on_sent is not None
        # Antes da entrega confirmada ao Telegram, target_version_id segue em v1.
        assert _latest_memory_for_owner(admin_url, owner_id)[2] == "pending"
        assert _latest_auth_for_memory(admin_url, owner_id, memory_id)[2] == v1_id

        # Simula entrega confirmada: só agora o alvo da pending vai para v2.
        first_reply.on_sent()
        assert _latest_auth_for_memory(admin_url, owner_id, memory_id)[2] == v2_id

        second_confirm = restarted.handle_confirm(
            owner_id,
            sid,
            telegram_user_id=1001,
            message_id=21,
        )
        assert "ativada" in second_confirm
        assert _latest_memory_for_owner(admin_url, owner_id)[2] == "active"
        assert _latest_memory_for_memory_version(admin_url, owner_id, memory_id) == v2_id
    finally:
        cleanup_and_check_residue(admin_url, [owner_id])


def _latest_memory_for_memory_version(admin_url: str, owner_id, memory_id):
    with psycopg.connect(admin_url) as connection:
        return connection.execute(
            """
            SELECT current_version_id
            FROM elion.memories
            WHERE owner_id = %s AND memory_id = %s
            """,
            (owner_id, memory_id),
        ).fetchone()[0]


def test_duplicate_pending_authorizations_refused_in_real_postgres():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        commands, memory_repo, auth_repo = _make_real_commands()

        commands.handle_propose(
            owner_id,
            "Proposta com autorização duplicada.",
            telegram_user_id=1001,
        )
        memory_id, version_id, _, _, _ = _latest_memory_for_owner(admin_url, owner_id)
        sid = short_memory_id(memory_id)

        extra_auth = MemoryAuthorization(
            owner_id=owner_id,
            resource_id=memory_id,
            operation=AuthorizationOperation.SAVE,
            target_version_id=version_id,
        )
        auth_repo.save_authorization(extra_auth)

        reply = commands.handle_confirm(
            owner_id,
            sid,
            telegram_user_id=1001,
            message_id=30,
        )
        assert "mais de uma autorização pendente" in reply
        assert _latest_memory_for_owner(admin_url, owner_id)[2] == "pending"
        with psycopg.connect(admin_url) as connection:
            auth_rows = connection.execute(
                """
                SELECT status, confirmation_reference, granted_at, denied_at, revoked_at
                FROM elion.memory_authorizations
                WHERE owner_id = %s AND resource_id = %s
                """,
                (owner_id, memory_id),
            ).fetchall()
        assert len(auth_rows) == 2
        assert all(
            row == ("pending", None, None, None, None) for row in auth_rows
        )
        assert memory_repo.list_active_memories(owner_id) == []
    finally:
        cleanup_and_check_residue(admin_url, [owner_id])


def test_expired_pending_expires_in_db_on_list_pending():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        commands, _, _ = _make_real_commands()

        commands.handle_propose(
            owner_id,
            "Proposta que já venceu.",
            telegram_user_id=1001,
        )
        memory_id, _, _, _, _ = _latest_memory_for_owner(admin_url, owner_id)
        auth_id, _, _, _, _ = _latest_auth_for_memory(admin_url, owner_id, memory_id)

        with psycopg.connect(admin_url) as connection:
            connection.execute(
                """
                UPDATE elion.memory_authorizations
                SET created_at = now() - interval '2 days',
                    expires_at = now() - interval '1 hour'
                WHERE authorization_id = %s
                """,
                (auth_id,),
            )

        listing = commands.handle_list(owner_id, "pendentes")
        assert "não tem memórias pendentes" in listing
        assert _latest_memory_for_owner(admin_url, owner_id)[2] == "expired"
        assert _latest_auth_for_memory(admin_url, owner_id, memory_id)[1] == "expired"
    finally:
        cleanup_and_check_residue(admin_url, [owner_id])


def test_sensitive_90_days_visible_when_expired_and_revocable_in_real_postgres():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        commands, memory_repo, _ = _make_real_commands()

        commands.handle_propose(
            owner_id,
            "--sensivel Dado sensível fictício de teste.",
            telegram_user_id=1001,
        )
        memory_id, _, _, sensitivity, _ = _latest_memory_for_owner(admin_url, owner_id)
        sid = short_memory_id(memory_id)
        assert sensitivity == SensitivityLevel.SENSITIVE.value

        before_activation = datetime.now(timezone.utc)
        reply = commands.handle_confirm(
            owner_id,
            sid,
            telegram_user_id=1001,
            message_id=40,
            sensitive_phrase_used=True,
        )
        after_activation = datetime.now(timezone.utc)
        assert "ativada" in reply

        _, _, status, _, valid_until = _latest_memory_for_owner(admin_url, owner_id)
        assert status == "active"
        assert valid_until is not None
        assert (
            before_activation + timedelta(days=SENSITIVE_REVALIDATION_DAYS) - timedelta(seconds=5)
            <= valid_until
            <= after_activation + timedelta(days=SENSITIVE_REVALIDATION_DAYS) + timedelta(seconds=5)
        )

        # Força vencimento de valid_until no banco e verifica visibilidade/revogação.
        with psycopg.connect(admin_url) as connection:
            connection.execute(
                """
                UPDATE elion.memories
                SET valid_until = now() - interval '1 day'
                WHERE memory_id = %s AND owner_id = %s
                """,
                (memory_id, owner_id),
            )

        assert memory_repo.list_active_memories(owner_id) == []
        listing = commands.handle_list(owner_id, "")
        assert sid in listing
        assert "Expirada" in listing

        revoke_reply = commands.handle_revoke(
            owner_id,
            sid,
            telegram_user_id=1001,
            message_id=41,
            sensitive_phrase_used=True,
        )
        assert "desativada" in revoke_reply
        assert _latest_memory_for_owner(admin_url, owner_id)[2] == "archived"
    finally:
        cleanup_and_check_residue(admin_url, [owner_id])


def test_resume_granted_and_revoked_partial_states_in_real_postgres():
    admin_url = require_lab_urls()
    owner_id = uuid4()

    try:
        insert_owners(admin_url, [owner_id])
        commands, memory_repo, auth_repo = _make_real_commands()

        # Estado parcial 1: autorização granted + memória pending.
        commands.handle_propose(
            owner_id,
            "Proposta pré-concedida.",
            telegram_user_id=1001,
        )
        mem_1_id, ver_1_id, _, _, _ = _latest_memory_for_owner(admin_url, owner_id)
        auth_1_id, _, _, _, _ = _latest_auth_for_memory(admin_url, owner_id, mem_1_id)
        sid_1 = short_memory_id(mem_1_id)
        auth_repo.grant_authorization(
            auth_1_id,
            owner_id,
            "pg-pre-granted-ref",
            target_version_id=ver_1_id,
        )

        pending_listing = commands.handle_list(owner_id, "pendentes")
        assert "Confirmação registrada (ativação pendente)" in pending_listing

        confirm_reply = commands.handle_confirm(
            owner_id,
            sid_1,
            telegram_user_id=1001,
            message_id=50,
        )
        assert "ativada" in confirm_reply
        assert _latest_memory_for_owner(admin_url, owner_id)[2] == "active"
        # Mantém a referência original, provando que não houve novo grant.
        assert _latest_auth_for_memory(admin_url, owner_id, mem_1_id)[3] == "pg-pre-granted-ref"

        # Estado parcial 2: autorização revoked + memória pending.
        commands.handle_propose(
            owner_id,
            "Proposta revogada na compensação.",
            telegram_user_id=1001,
        )
        with psycopg.connect(admin_url) as connection:
            mem_2_id, ver_2_id = connection.execute(
                """
                SELECT memory_id, current_version_id
                FROM elion.memories
                WHERE owner_id = %s AND memory_id <> %s
                """,
                (owner_id, mem_1_id),
            ).fetchone()
        auth_2_id, _, _, _, _ = _latest_auth_for_memory(admin_url, owner_id, mem_2_id)
        auth_repo.grant_authorization(
            auth_2_id,
            owner_id,
            "pg-temp-grant",
            target_version_id=ver_2_id,
        )
        auth_repo.revoke_authorization(auth_2_id, owner_id)

        after_cleanup_list = commands.handle_list(owner_id, "pendentes")
        assert "não tem memórias pendentes" in after_cleanup_list
        with psycopg.connect(admin_url) as connection:
            mem_2_status = connection.execute(
                "SELECT status FROM elion.memories WHERE owner_id = %s AND memory_id = %s",
                (owner_id, mem_2_id),
            ).fetchone()[0]
        assert mem_2_status == "archived"
        assert len(memory_repo.list_active_memories(owner_id)) == 1
    finally:
        cleanup_and_check_residue(admin_url, [owner_id])


def test_find_and_update_pending_target_version_sql_and_isolation():
    admin_url = require_lab_urls()
    owner_a = uuid4()
    owner_b = uuid4()

    try:
        insert_owners(admin_url, [owner_a, owner_b])
        commands, memory_repo, auth_repo = _make_real_commands()

        commands.handle_propose(
            owner_a,
            "Proposta para teste SQL de autorização.",
            telegram_user_id=1001,
        )
        memory_id, v1_id, _, _, _ = _latest_memory_for_owner(admin_url, owner_a)
        loaded = memory_repo.get_memory(memory_id, owner_a)
        assert loaded is not None
        version_2 = MemoryVersion(
            memory_id=memory_id,
            version_number=2,
            content="Segunda versão para update_pending_target_version.",
            confidence=0.95,
            source_ids=loaded[1].source_ids,
            previous_version_id=v1_id,
        )
        memory_repo.add_version(memory_id, owner_a, version_2, loaded[2])
        v2_id = version_2.version_id

        found_a = auth_repo.find_pending_save_authorization(owner_a, memory_id)
        assert found_a is not None
        assert found_a.target_version_id == v1_id
        assert auth_repo.find_pending_save_authorization(owner_b, memory_id) is None

        with pytest.raises(ValueError):
            auth_repo.update_pending_target_version(
                found_a.authorization_id,
                owner_b,
                v2_id,
            )
        assert _latest_auth_for_memory(admin_url, owner_a, memory_id)[2] == v1_id

        updated = auth_repo.update_pending_target_version(
            found_a.authorization_id,
            owner_a,
            v2_id,
        )
        assert updated.target_version_id == v2_id
        assert _latest_auth_for_memory(admin_url, owner_a, memory_id)[2] == v2_id
    finally:
        cleanup_and_check_residue(admin_url, [owner_a, owner_b])


def test_rls_isolates_without_owner_filter_as_elion_backend():
    admin_url = require_lab_urls()
    owner_a = uuid4()
    owner_b = uuid4()

    try:
        insert_owners(admin_url, [owner_a, owner_b])
        commands, _, _ = _make_real_commands()

        commands.handle_propose(owner_a, "Memória RLS dono A.", telegram_user_id=1001)
        commands.handle_propose(owner_b, "Memória RLS dono B.", telegram_user_id=1002)
        mem_a_id = _latest_memory_for_owner(admin_url, owner_a)[0]
        mem_b_id = _latest_memory_for_owner(admin_url, owner_b)[0]
        auth_a_id = _latest_auth_for_memory(admin_url, owner_a, mem_a_id)[0]
        auth_b_id = _latest_auth_for_memory(admin_url, owner_b, mem_b_id)[0]

        for owner, expected_mem, expected_auth in (
            (owner_a, mem_a_id, auth_a_id),
            (owner_b, mem_b_id, auth_b_id),
        ):
            with create_memory_backend_connection() as connection:
                set_memory_backend_context(connection, owner)
                memory_rows = connection.execute(
                    "SELECT memory_id, owner_id FROM elion.memories"
                ).fetchall()
                auth_rows = connection.execute(
                    "SELECT authorization_id, owner_id FROM elion.memory_authorizations"
                ).fetchall()
            assert memory_rows == [(expected_mem, owner)]
            assert auth_rows == [(expected_auth, owner)]
    finally:
        cleanup_and_check_residue(admin_url, [owner_a, owner_b])
