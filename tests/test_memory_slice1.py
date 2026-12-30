"""Testes unitários da Fatia 1 (motor) da experiência de memória confiável."""

import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.context.assembly import ContextAssembly
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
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
from elion.core.memory.proposals import MemoryProposalService
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.sources import MemorySource
from elion.core.memory.versions import MemoryVersion
from elion.core.providers.mock import MockAIProvider


class _FakeCursor:
    def __init__(self, handler):
        self.handler = handler
        self.rowcount = 0
        self._result = None
        self._rows = []

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=()):
        self.handler(self, sql, params)

    def fetchone(self):
        return self._result

    def fetchall(self):
        return list(self._rows)


class _FakeConnection:
    def __init__(self, handler):
        self.handler = handler

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def execute(self, sql, params=None):
        return None

    def cursor(self):
        return _FakeCursor(self.handler)


def _make_memory_bundle(
    owner_id,
    *,
    content="Prefere respostas curtas.",
    status=MemoryStatus.PENDING,
    sensitivity=SensitivityLevel.COMMON,
    source_reference="telegram:msg-1",
    description="Conversa no Telegram",
):
    memory_id = uuid4()
    version_id = uuid4()
    source_id = uuid4()
    now = datetime.now(timezone.utc)
    source = MemorySource(
        source_id=source_id,
        owner_id=owner_id,
        source_type=SourceType.CONVERSATION,
        source_reference=source_reference,
        description=description,
        created_at=now,
    )
    memory = Memory(
        memory_id=memory_id,
        owner_id=owner_id,
        category=MemoryCategory.PREFERENCE,
        nature=InformationNature.EXPLICIT,
        sensitivity=sensitivity,
        status=status,
        current_version_id=version_id,
        created_at=now,
        updated_at=now,
    )
    version = MemoryVersion(
        version_id=version_id,
        memory_id=memory_id,
        version_number=1,
        content=content,
        confidence=0.95,
        source_ids=(source_id,),
        created_at=now,
    )
    return memory, version, source


def test_memory_authorization_legacy_without_target_version_id():
    owner_id = uuid4()
    memory_id = uuid4()
    now = datetime.now(timezone.utc)

    legacy = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory_id,
        operation=AuthorizationOperation.SAVE,
        status=AuthorizationStatus.GRANTED,
        confirmation_reference="legacy-ref",
        created_at=now - timedelta(days=1),
        granted_at=now,
    )
    assert legacy.target_version_id is None

    with pytest.raises(TypeError, match="target_version_id"):
        MemoryAuthorization(
            owner_id=owner_id,
            resource_id=memory_id,
            operation=AuthorizationOperation.SAVE,
            target_version_id="nao-e-uuid",
        )


def test_activate_memory_rejects_null_and_divergent_target_version_id():
    owner_id = uuid4()
    memory_id = uuid4()
    auth_id = uuid4()
    current_version_id = uuid4()
    wrong_version_id = uuid4()

    for bad_target, expected_match in (
        (None, "vinculada à versão atual"),
        (wrong_version_id, "diverge da versão atual"),
    ):
        def handler(cursor, sql, params, target=bad_target):
            normalized = " ".join(sql.split())
            if "FROM elion.memories" in normalized:
                cursor._result = (memory_id, owner_id, "pending", current_version_id)
            elif "FROM elion.memory_authorizations" in normalized:
                cursor._result = (
                    auth_id,
                    owner_id,
                    memory_id,
                    "save",
                    "granted",
                    "owner-confirmation",
                    None,
                    target,
                )

        repository = MemoryRepository(
            connection_factory=lambda h=handler: _FakeConnection(h)
        )
        with pytest.raises(ValueError, match=expected_match):
            repository.activate_memory(memory_id, owner_id, auth_id)


def test_version_swap_between_grant_and_activate_is_rejected():
    owner_id = uuid4()
    memory, version_1, source = _make_memory_bundle(
        owner_id, content="Texto original autorizado."
    )
    version_2_id = uuid4()
    memory_state = {
        "memory_id": memory.memory_id,
        "owner_id": owner_id,
        "status": "pending",
        "current_version_id": version_1.version_id,
    }
    auth_state = {}

    def handler(cursor, sql, params):
        normalized = " ".join(sql.split())
        if "INSERT INTO elion.memory_authorizations" in normalized:
            auth_state.update({
                "authorization_id": params[0],
                "owner_id": params[1],
                "resource_id": params[2],
                "operation": params[3],
                "status": params[4],
                "confirmation_reference": params[5],
                "created_at": params[6],
                "granted_at": params[7],
                "denied_at": params[8],
                "revoked_at": params[9],
                "expires_at": params[10],
                "target_version_id": params[11],
            })
            cursor.rowcount = 1
        elif "FROM elion.memory_authorizations" in normalized:
            if "SELECT authorization_id, owner_id, resource_id" in normalized:
                cursor._result = (
                    auth_state["authorization_id"],
                    auth_state["owner_id"],
                    auth_state["resource_id"],
                    auth_state["operation"],
                    auth_state["status"],
                    auth_state["confirmation_reference"],
                    auth_state["expires_at"],
                    auth_state["target_version_id"],
                )
            else:
                cursor._result = (
                    auth_state["owner_id"],
                    auth_state["resource_id"],
                    auth_state["operation"],
                    auth_state["authorization_id"],
                    auth_state["status"],
                    auth_state["confirmation_reference"],
                    auth_state["created_at"],
                    auth_state["granted_at"],
                    auth_state["denied_at"],
                    auth_state["revoked_at"],
                    auth_state["expires_at"],
                    auth_state["target_version_id"],
                )
        elif "UPDATE elion.memory_authorizations" in normalized:
            auth_state["status"] = params[0]
            auth_state["confirmation_reference"] = params[1]
            auth_state["target_version_id"] = params[2]
            auth_state["granted_at"] = params[3]
            cursor.rowcount = 1
        elif "FROM elion.memories" in normalized:
            cursor._result = (
                memory_state["memory_id"],
                memory_state["owner_id"],
                memory_state["status"],
                memory_state["current_version_id"],
            )

    factory = lambda: _FakeConnection(handler)
    auth_repo = MemoryAuthorizationRepository(connection_factory=factory)
    mem_repo = MemoryRepository(connection_factory=factory)

    auth = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory.memory_id,
        operation=AuthorizationOperation.SAVE,
    )
    auth_repo.save_authorization(auth)
    granted = auth_repo.grant_authorization(
        auth.authorization_id,
        owner_id,
        "confirm-v1",
        target_version_id=version_1.version_id,
    )
    assert granted.target_version_id == version_1.version_id

    # Simula troca de versão enquanto ainda pending (antes do activate).
    memory_state["current_version_id"] = version_2_id

    with pytest.raises(ValueError, match="diverge da versão atual"):
        mem_repo.activate_memory(memory.memory_id, owner_id, auth.authorization_id)

    assert memory_state["status"] == "pending"


def test_grant_authorization_rejects_mismatched_prebound_version():
    owner_id = uuid4()
    memory_id = uuid4()
    bound_version = uuid4()
    other_version = uuid4()
    auth = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=memory_id,
        operation=AuthorizationOperation.SAVE,
        target_version_id=bound_version,
    )

    def handler(cursor, sql, params):
        cursor._result = (
            auth.owner_id,
            auth.resource_id,
            auth.operation.value,
            auth.authorization_id,
            auth.status.value,
            auth.confirmation_reference,
            auth.created_at,
            auth.granted_at,
            auth.denied_at,
            auth.revoked_at,
            auth.expires_at,
            auth.target_version_id,
        )

    repo = MemoryAuthorizationRepository(
        connection_factory=lambda: _FakeConnection(handler)
    )
    with pytest.raises(ValueError, match="diverge da versão já vinculada"):
        repo.grant_authorization(
            auth.authorization_id,
            owner_id,
            "confirm",
            target_version_id=other_version,
        )


def test_revoke_memory_archives_active_and_revokes_authorization():
    owner_id = uuid4()
    memory, version, _ = _make_memory_bundle(owner_id, status=MemoryStatus.ACTIVE)
    memory_state = {
        "memory_id": memory.memory_id,
        "owner_id": owner_id,
        "status": "active",
    }
    auth_state = {
        "owner_id": owner_id,
        "resource_id": memory.memory_id,
        "operation": "save",
        "status": "granted",
        "confirmation_reference": "confirm-v1",
        "target_version_id": version.version_id,
        "revoked_at": None,
    }
    executed = []

    def handler(cursor, sql, params):
        normalized = " ".join(sql.split())
        executed.append((normalized, params))
        if "SELECT memory_id, owner_id, status FROM elion.memories" in normalized:
            cursor._result = (
                memory_state["memory_id"],
                memory_state["owner_id"],
                memory_state["status"],
            )
        elif "UPDATE elion.memories" in normalized:
            assert "status = 'active'" in normalized
            memory_state["status"] = params[0]
            cursor.rowcount = 1
        elif "UPDATE elion.memory_authorizations" in normalized:
            assert "revocation_confirmation_reference = %s" in normalized
            assert " confirmation_reference =" not in normalized
            assert params[2:] == (owner_id, memory.memory_id)
            auth_state["status"] = params[0]
            auth_state["revocation_confirmation_reference"] = params[1]
            auth_state["revoked_at"] = datetime.now(timezone.utc)
            cursor.rowcount = 1
        elif "FROM elion.memories m" in normalized:
            cursor._rows = [] if memory_state["status"] != "active" else [()]

    repo = MemoryRepository(connection_factory=lambda: _FakeConnection(handler))
    repo.revoke_memory(memory.memory_id, owner_id, "revoke-ref-1")

    assert memory_state["status"] == "archived"
    assert auth_state["status"] == "revoked"
    assert (
        auth_state["confirmation_reference"],
        auth_state["revocation_confirmation_reference"],
    ) == ("confirm-v1", "revoke-ref-1")
    assert auth_state["target_version_id"] == version.version_id
    assert auth_state["revoked_at"] is not None
    assert all("DELETE" not in sql for sql, _ in executed)
    assert repo.list_active_memories(owner_id) == []


def test_revoke_memory_rejects_blank_reference_and_non_active():
    owner_id = uuid4()
    memory_id = uuid4()
    factory = Mock()
    repo = MemoryRepository(connection_factory=factory)

    for blank in ("", "   "):
        with pytest.raises(ValueError, match="confirmation_reference"):
            repo.revoke_memory(memory_id, owner_id, blank)
    factory.assert_not_called()

    def handler(cursor, sql, params):
        cursor._result = (memory_id, owner_id, "pending")

    repo_pending = MemoryRepository(
        connection_factory=lambda: _FakeConnection(handler)
    )
    with pytest.raises(ValueError, match="precisa estar ativa"):
        repo_pending.revoke_memory(memory_id, owner_id, "revoke-ref")


def test_revoke_authorization_transitions_granted_to_revoked():
    owner_id = uuid4()
    now = datetime.now(timezone.utc)
    auth = MemoryAuthorization(
        owner_id=owner_id,
        resource_id=uuid4(),
        operation=AuthorizationOperation.SAVE,
        status=AuthorizationStatus.GRANTED,
        confirmation_reference="confirm-orig",
        target_version_id=uuid4(),
        created_at=now - timedelta(hours=1),
        granted_at=now - timedelta(minutes=30),
    )

    def handler(cursor, sql, params):
        normalized = " ".join(sql.split())
        if "SELECT" in normalized:
            cursor._result = (
                auth.owner_id,
                auth.resource_id,
                auth.operation.value,
                auth.authorization_id,
                auth.status.value,
                auth.confirmation_reference,
                auth.created_at,
                auth.granted_at,
                auth.denied_at,
                auth.revoked_at,
                auth.expires_at,
                auth.target_version_id,
            )
        elif "UPDATE elion.memory_authorizations" in normalized:
            assert "status = 'granted'" in normalized
            cursor.rowcount = 1

    repo = MemoryAuthorizationRepository(
        connection_factory=lambda: _FakeConnection(handler)
    )
    revoked = repo.revoke_authorization(auth.authorization_id, owner_id)
    assert revoked.status == AuthorizationStatus.REVOKED
    assert revoked.confirmation_reference == "confirm-orig"
    assert revoked.target_version_id == auth.target_version_id
    assert revoked.revoked_at is not None


def test_list_memories_with_sources_returns_readable_sources_and_isolates_owner():
    owner_a = uuid4()
    owner_b = uuid4()
    mem_a, ver_a, src_a = _make_memory_bundle(
        owner_a,
        content="Gosta de café sem açúcar.",
        status=MemoryStatus.PENDING,
        source_reference="telegram:10",
        description="Mensagem explícita no Telegram",
    )
    mem_b, ver_b, src_b = _make_memory_bundle(
        owner_b,
        content="Dado de outro usuário.",
        status=MemoryStatus.ACTIVE,
        source_reference="telegram:99",
        description="Outro dono",
    )
    rows_by_owner = {
        owner_a: [
            (
                mem_a.memory_id, mem_a.owner_id, mem_a.category.value,
                mem_a.nature.value, mem_a.sensitivity.value, mem_a.status.value,
                mem_a.current_version_id, mem_a.created_at, mem_a.updated_at,
                mem_a.valid_from, mem_a.valid_until,
                ver_a.version_id, ver_a.memory_id, ver_a.version_number,
                ver_a.content, ver_a.confidence, ver_a.previous_version_id,
                ver_a.created_at,
                src_a.source_id, src_a.owner_id, src_a.source_type.value,
                src_a.source_reference, src_a.description, src_a.created_at,
            )
        ],
        owner_b: [
            (
                mem_b.memory_id, mem_b.owner_id, mem_b.category.value,
                mem_b.nature.value, mem_b.sensitivity.value, mem_b.status.value,
                mem_b.current_version_id, mem_b.created_at, mem_b.updated_at,
                mem_b.valid_from, mem_b.valid_until,
                ver_b.version_id, ver_b.memory_id, ver_b.version_number,
                ver_b.content, ver_b.confidence, ver_b.previous_version_id,
                ver_b.created_at,
                src_b.source_id, src_b.owner_id, src_b.source_type.value,
                src_b.source_reference, src_b.description, src_b.created_at,
            )
        ],
    }
    captured_sql = []

    def handler(cursor, sql, params):
        captured_sql.append((" ".join(sql.split()), params))
        cursor._rows = rows_by_owner.get(params[0], [])

    repo = MemoryRepository(connection_factory=lambda: _FakeConnection(handler))
    result_a = repo.list_memories_with_sources(owner_a)

    assert len(result_a) == 1
    loaded_mem, loaded_ver, loaded_sources = result_a[0]
    assert loaded_mem.owner_id == owner_a
    assert loaded_mem.status == MemoryStatus.PENDING
    assert loaded_ver.content == "Gosta de café sem açúcar."
    assert len(loaded_sources) == 1
    assert loaded_sources[0].source_type == SourceType.CONVERSATION
    assert loaded_sources[0].source_reference == "telegram:10"
    assert loaded_sources[0].description == "Mensagem explícita no Telegram"
    assert "m.sensitivity <> 'credentials'" in captured_sql[0][0]
    assert "m.owner_id = %s" in captured_sql[0][0]

    with pytest.raises(ValueError, match="ao menos um MemoryStatus"):
        repo.list_memories_with_sources(owner_a, statuses=())


def test_credentials_rejected_in_proposal_and_save_memory():
    owner_id = uuid4()
    mem, ver, src = _make_memory_bundle(
        owner_id,
        content="segredo-ficticio",
        sensitivity=SensitivityLevel.CREDENTIALS,
    )
    factory = Mock()
    repo = MemoryRepository(connection_factory=factory)
    service = MemoryProposalService(repository=repo)

    with pytest.raises(ValueError, match="Credenciais"):
        service.propose(
            owner_id=owner_id,
            content="segredo-ficticio",
            category=MemoryCategory.KNOWLEDGE,
            nature=InformationNature.EXPLICIT,
            sensitivity=SensitivityLevel.CREDENTIALS,
            source=src,
            confidence=0.9,
        )

    with pytest.raises(ValueError, match="credentials"):
        repo.save_memory(mem, ver, [src])

    factory.assert_not_called()


def test_context_assembly_used_memory_ids_respects_limits():
    assembler = ContextAssembly(max_messages=10, max_memories=5, max_memory_chars=120)
    ids = [f"mem-{i}" for i in range(7)]
    memories = [f"Fato fictício numero {i} com texto extra" for i in range(7)]

    messages, used_ids = assembler.assemble_with_memory_usage(
        [],
        "Pergunta atual",
        memories=memories,
        memory_ids=ids,
    )

    assert len(used_ids) < 5
    assert used_ids == tuple(ids[: len(used_ids)])
    assert messages[0]["role"] == "user"
    assert "Fato fictício numero 0" in messages[0]["content"]
    assert "Fato fictício numero 6" not in messages[0]["content"]

    no_mem_msgs, no_mem_ids = assembler.assemble_with_memory_usage(
        [ConversationMessage(role="user", content="oi")],
        "Agora",
        memories=["   "],
        memory_ids=["mem-blank"],
    )
    assert no_mem_ids == ()
    assert len(no_mem_msgs) == 1


def test_assistant_exposes_used_memory_ids_without_persisting_memory_text(tmp_path):
    owner_id = uuid4()
    mem_1, ver_1, _ = _make_memory_bundle(owner_id, content="MEMORIA_AUXILIAR_UNICA_1")
    mem_2, ver_2, _ = _make_memory_bundle(owner_id, content="MEMORIA_AUXILIAR_UNICA_2")

    class FakeRepo:
        def list_active_memories(self, received_owner_id):
            assert received_owner_id == owner_id
            return [(mem_1, ver_1), (mem_2, ver_2)]

    manager = SessionManager(
        storage=SQLiteConversationStorage(tmp_path / "conversations.db")
    )
    try:
        assistant = ElionAssistant(
            provider=MockAIProvider(),
            session_manager=manager,
            memory_repository=FakeRepo(),
        )
        result = assistant.process_message_result(
            "Olá",
            user_id=str(owner_id),
            owner_id=owner_id,
        )
        assert result.response == "Resposta simulada: Olá"
        assert result.used_memory_ids == (str(mem_1.memory_id), str(mem_2.memory_id))

        session = manager.get_or_create_main_session(str(owner_id))
        history = manager.get_history(str(owner_id), session.session_id)
        joined = " ".join(msg.content for msg in history)
        assert "MEMORIA_AUXILIAR_UNICA_1" not in joined
        assert "MEMORIA_AUXILIAR_UNICA_2" not in joined

        # Fallback sem repositório retorna tupla vazia.
        assistant_no_mem = ElionAssistant(
            provider=MockAIProvider(),
            session_manager=manager,
        )
        fallback = assistant_no_mem.process_message_result(
            "Oi",
            user_id=str(owner_id),
            owner_id=owner_id,
        )
        assert fallback.used_memory_ids == ()
    finally:
        manager.close()


def test_migration_protects_granted_version_and_preserves_both_references():
    migration = (
        Path(__file__).resolve().parents[1] / "supabase" / "migrations"
        / "20261230120000_bind_memory_authorization_version.sql"
    )
    sql = " ".join(migration.read_text(encoding="utf-8").split())
    assert "ADD COLUMN IF NOT EXISTS revocation_confirmation_reference TEXT" in sql
    assert (
        "IF OLD.status = 'granted' AND NEW.target_version_id IS DISTINCT FROM "
        "OLD.target_version_id THEN RAISE EXCEPTION"
    ) in sql
    assert (
        "BEFORE UPDATE ON elion.memory_authorizations FOR EACH ROW "
        "EXECUTE FUNCTION elion_private.protect_granted_memory_version()"
    ) in sql


def test_list_with_sources_validity_only_filters_active_memories():
    owner = uuid4()
    captured = []

    def handler(cursor, sql, params):
        captured.append((sql, params))

    repo = MemoryRepository(connection_factory=lambda: _FakeConnection(handler))
    repo.list_memories_with_sources(owner)
    sql, (owner_id, statuses) = captured[0]
    assert owner_id == owner
    # Executa o WHERE real com relógio fixo, adaptando apenas os parâmetros do PostgreSQL.
    where = sql.split("WHERE", 1)[1].split("ORDER BY", 1)[0]
    where = where.replace("= ANY(%s)", "IN (?, ?)").replace("%s", "?")
    with closing(sqlite3.connect(":memory:")) as db:
        db.create_function("now", 0, lambda: 10)
        db.execute("CREATE TABLE cases_ (id, owner_id, status, sensitivity, valid_from, valid_until)")
        db.executemany(
            "INSERT INTO cases_ VALUES (?, ?, ?, 'common', ?, ?)",
            [
                ("future", str(owner), "active", 11, None),
                ("expired", str(owner), "active", None, 9),
                ("ends_now", str(owner), "active", None, 10),
                ("starts_now", str(owner), "active", 10, 11),
                ("open", str(owner), "active", None, None),
                ("pending", str(owner), "pending", None, 9),
            ],
        )
        rows = db.execute("SELECT m.id FROM cases_ m WHERE " + where, (str(owner_id), *statuses))
        assert {row[0] for row in rows} == {"starts_now", "open", "pending"}
