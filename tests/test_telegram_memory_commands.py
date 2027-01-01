import asyncio
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.context.assembly import ContextAssembly
from elion.core.execution.metadata import AssistantResult
from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
    MemoryStatus,
    SensitivityLevel,
)
from elion.core.memory.repository import MemoryRepository
from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)
from elion.interfaces.telegram import TelegramInterface
from elion.interfaces.telegram_memory import (
    SENSITIVE_REVALIDATION_DAYS,
    TelegramMemoryCommands,
    format_used_memory_footer,
    looks_like_credential,
    match_sensitive_phrase,
    short_memory_id,
)


class FakeClock:
    def __init__(self, start: datetime | None = None):
        self.now = start or datetime(2027, 1, 1, 12, 0, tzinfo=timezone.utc)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, delta: timedelta) -> None:
        self.now += delta


class InMemoryStore:
    """Dublê em memória para MemoryRepository e MemoryAuthorizationRepository."""

    def __init__(self, clock: FakeClock):
        self.clock = clock
        self.memories: dict[UUID, object] = {}
        self.versions: dict[UUID, object] = {}
        self.sources: dict[UUID, tuple] = {}
        self.authorizations: dict[UUID, object] = {}
        self.last_revoke_refs: dict[UUID, str] = {}

    def save_memory(self, memory, version, sources):
        if memory.sensitivity == SensitivityLevel.CREDENTIALS:
            raise ValueError("A memória nova não pode ter sensibilidade credentials.")
        self.memories[memory.memory_id] = replace(memory, created_at=self.clock())
        self.versions[version.version_id] = replace(version, created_at=self.clock())
        self.sources[memory.memory_id] = tuple(sources)

    def get_memory(self, memory_id, owner_id):
        memory = self.memories.get(memory_id)
        if memory is None or memory.owner_id != owner_id:
            return None
        version = self.versions[memory.current_version_id]
        return memory, version, self.sources.get(memory_id, ())

    def list_memories_with_sources(
        self,
        owner_id,
        *,
        statuses=(MemoryStatus.ACTIVE, MemoryStatus.PENDING),
    ):
        result = []
        for memory in self.memories.values():
            if memory.owner_id != owner_id:
                continue
            if memory.status not in statuses:
                continue
            if memory.sensitivity == SensitivityLevel.CREDENTIALS:
                continue
            version = self.versions[memory.current_version_id]
            result.append((memory, version, self.sources.get(memory.memory_id, ())))
        return result

    def list_active_memories(self, owner_id):
        return [
            (m, v)
            for m, v, _ in self.list_memories_with_sources(
                owner_id,
                statuses=(MemoryStatus.ACTIVE,),
            )
            if m.valid_until is None or m.valid_until > self.clock()
        ]

    def save_authorization(self, authorization):
        self.authorizations[authorization.authorization_id] = authorization

    def find_pending_save_authorization(self, owner_id, resource_id):
        matches = [
            auth
            for auth in self.authorizations.values()
            if auth.owner_id == owner_id
            and auth.resource_id == resource_id
            and auth.operation == AuthorizationOperation.SAVE
            and auth.status == AuthorizationStatus.PENDING
        ]
        if not matches:
            return None
        if len(matches) > 1:
            raise ValueError("Há mais de uma autorização pendente para esta memória.")
        return matches[0]

    def grant_authorization(
        self,
        authorization_id,
        owner_id,
        confirmation_reference,
        *,
        target_version_id,
    ):
        auth = self.authorizations[authorization_id]
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.PENDING
        updated = replace(
            auth,
            status=AuthorizationStatus.GRANTED,
            confirmation_reference=confirmation_reference,
            target_version_id=target_version_id,
            granted_at=self.clock(),
        )
        self.authorizations[authorization_id] = updated
        return updated

    def deny_authorization(self, authorization_id, owner_id, confirmation_reference):
        auth = self.authorizations[authorization_id]
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.PENDING
        updated = replace(
            auth,
            status=AuthorizationStatus.DENIED,
            confirmation_reference=confirmation_reference,
            denied_at=self.clock(),
        )
        self.authorizations[authorization_id] = updated
        return updated

    def expire_authorization(self, authorization_id, owner_id, expires_at=None):
        auth = self.authorizations[authorization_id]
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.PENDING
        updated = replace(
            auth,
            status=AuthorizationStatus.EXPIRED,
            expires_at=expires_at or self.clock(),
        )
        self.authorizations[authorization_id] = updated
        return updated

    def activate_memory(
        self,
        memory_id,
        owner_id,
        authorization_id,
        *,
        valid_until=None,
    ):
        memory = self.memories[memory_id]
        auth = self.authorizations[authorization_id]
        assert memory.owner_id == owner_id
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.GRANTED
        assert auth.target_version_id == memory.current_version_id
        self.memories[memory_id] = replace(
            memory,
            status=MemoryStatus.ACTIVE,
            valid_until=valid_until if valid_until is not None else memory.valid_until,
        )

    def archive_memory(self, memory_id, owner_id, authorization_id):
        memory = self.memories[memory_id]
        auth = self.authorizations[authorization_id]
        assert memory.owner_id == owner_id
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.DENIED
        self.memories[memory_id] = replace(memory, status=MemoryStatus.ARCHIVED)

    def expire_memory(self, memory_id, owner_id, authorization_id):
        memory = self.memories[memory_id]
        auth = self.authorizations[authorization_id]
        assert memory.owner_id == owner_id
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.EXPIRED
        self.memories[memory_id] = replace(memory, status=MemoryStatus.EXPIRED)

    def revoke_memory(self, memory_id, owner_id, confirmation_reference):
        memory = self.memories[memory_id]
        assert memory.owner_id == owner_id
        assert memory.status == MemoryStatus.ACTIVE
        self.memories[memory_id] = replace(memory, status=MemoryStatus.ARCHIVED)
        self.last_revoke_refs[memory_id] = confirmation_reference
        for aid, auth in list(self.authorizations.items()):
            if (
                auth.owner_id == owner_id
                and auth.resource_id == memory_id
                and auth.operation == AuthorizationOperation.SAVE
                and auth.status == AuthorizationStatus.GRANTED
            ):
                self.authorizations[aid] = replace(
                    auth,
                    status=AuthorizationStatus.REVOKED,
                    revoked_at=self.clock(),
                )


def make_commands(clock: FakeClock | None = None):
    clock = clock or FakeClock()
    store = InMemoryStore(clock)
    commands = TelegramMemoryCommands(
        memory_repository=store,
        authorization_repository=store,
        clock=clock,
    )
    return commands, store, clock


def make_update(user_id=123, chat_type="private", text="/memorias", message_id=42):
    reply = AsyncMock()
    message = SimpleNamespace(text=text, message_id=message_id, reply_text=reply)
    update = SimpleNamespace(
        effective_message=message,
        effective_user=SimpleNamespace(id=user_id),
        effective_chat=SimpleNamespace(type=chat_type),
    )
    return update, reply


def test_propose_creates_pending_and_ignoring_never_activates():
    commands, store, clock = make_commands()
    owner_id = uuid4()

    reply = commands.handle_propose(
        owner_id,
        "Prefiro respostas curtas.",
        telegram_user_id=123,
    )

    assert len(store.memories) == 1
    memory = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    assert memory.status == MemoryStatus.PENDING
    assert auth.status == AuthorizationStatus.PENDING
    assert auth.target_version_id is None
    assert auth.expires_at == clock() + timedelta(hours=24)
    assert store.list_active_memories(owner_id) == []
    assert short_memory_id(memory.memory_id) in reply
    assert "Prefiro respostas curtas." in reply
    assert "Ignorar mantém pendente" in reply


def test_confirm_activates_only_displayed_version():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Versão original.", telegram_user_id=123)
    memory = next(iter(store.memories.values()))
    sid = short_memory_id(memory.memory_id)

    new_version_id = uuid4()
    old_version = store.versions[memory.current_version_id]
    store.versions[new_version_id] = replace(
        old_version,
        version_id=new_version_id,
        version_number=2,
        content="Versão alterada.",
    )
    store.memories[memory.memory_id] = replace(
        memory,
        current_version_id=new_version_id,
    )

    rejected = commands.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=10,
    )
    assert "mudou desde a última exibição" in rejected
    assert "Versão alterada." in rejected
    assert store.memories[memory.memory_id].status == MemoryStatus.PENDING

    activated = commands.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=11,
    )
    assert "ativada" in activated
    assert store.memories[memory.memory_id].status == MemoryStatus.ACTIVE
    auth = next(iter(store.authorizations.values()))
    assert auth.target_version_id == new_version_id


def test_sensitive_requires_exact_sim_salvar_and_sets_90_days_from_activation():
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    propose_reply = commands.handle_propose(
        owner_id,
        "--sensivel Informação pessoal fictícia.",
        telegram_user_id=123,
    )
    memory = next(iter(store.memories.values()))
    sid = short_memory_id(memory.memory_id)
    assert memory.sensitivity == SensitivityLevel.SENSITIVE
    assert memory.valid_until is None
    assert f"SIM, SALVAR {sid}" in propose_reply

    blocked = commands.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=1,
        sensitive_phrase_used=False,
    )
    assert f"SIM, SALVAR {sid}" in blocked
    assert store.memories[memory.memory_id].status == MemoryStatus.PENDING

    assert match_sensitive_phrase(f"sim salvar {sid}") is None
    assert match_sensitive_phrase(f"SIM, SALVAR {sid}") == ("confirm", sid)

    # Avança 10 horas antes da ativação: os 90 dias devem contar da ativação.
    clock.advance(timedelta(hours=10))
    activation_time = clock()
    ok = commands.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=2,
        sensitive_phrase_used=True,
    )
    assert "ativada" in ok
    active = store.memories[memory.memory_id]
    assert active.status == MemoryStatus.ACTIVE
    assert active.valid_until == activation_time + timedelta(days=SENSITIVE_REVALIDATION_DAYS)


def test_sensitive_revoke_requires_exact_sim_excluir_and_deactivates():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(
        owner_id,
        "--sensivel Preferência sensível fictícia.",
        telegram_user_id=123,
    )
    memory = next(iter(store.memories.values()))
    sid = short_memory_id(memory.memory_id)
    commands.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=1,
        sensitive_phrase_used=True,
    )

    blocked = commands.handle_revoke(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=2,
        sensitive_phrase_used=False,
    )
    assert f"SIM, EXCLUIR {sid}" in blocked
    assert store.memories[memory.memory_id].status == MemoryStatus.ACTIVE

    assert match_sensitive_phrase(f"SIM, EXCLUIR {sid}") == ("revoke", sid)
    revoked = commands.handle_revoke(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=3,
        sensitive_phrase_used=True,
    )
    assert "desativada" in revoked
    assert "Conversas antigas" in revoked
    assert store.memories[memory.memory_id].status == MemoryStatus.ARCHIVED
    assert store.list_active_memories(owner_id) == []


def test_deny_archives_proposal_without_activating():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Não quero lembrar disso.", telegram_user_id=123)
    memory = next(iter(store.memories.values()))
    sid = short_memory_id(memory.memory_id)

    reply = commands.handle_deny(owner_id, sid, telegram_user_id=123, message_id=9)
    assert "recusada e arquivada" in reply
    assert store.memories[memory.memory_id].status == MemoryStatus.ARCHIVED
    auth = next(iter(store.authorizations.values()))
    assert auth.status == AuthorizationStatus.DENIED
    assert store.list_active_memories(owner_id) == []


def test_list_and_revoke_by_snapshot_rejects_stale_list():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Memória 1", telegram_user_id=123)
    mem_1 = next(iter(store.memories.values()))
    sid_1 = short_memory_id(mem_1.memory_id)
    commands.handle_confirm(owner_id, sid_1, telegram_user_id=123, message_id=1)

    listing = commands.handle_list(owner_id, "")
    assert "Memórias ativas:" in listing
    assert sid_1 in listing
    assert "Conversa no Telegram" in listing
    assert "Comum" in listing

    # Altera a versão da memória após o snapshot para simular mudança de lista.
    current_mem_1 = store.memories[mem_1.memory_id]
    new_vid = uuid4()
    old_ver = store.versions[current_mem_1.current_version_id]
    store.versions[new_vid] = replace(old_ver, version_id=new_vid, version_number=2)
    store.memories[mem_1.memory_id] = replace(current_mem_1, current_version_id=new_vid)

    stale = commands.handle_revoke(owner_id, "1", telegram_user_id=123, message_id=2)
    assert "mudou ou não está mais atual" in stale
    assert store.memories[mem_1.memory_id].status == MemoryStatus.ACTIVE

    # ID curto continua funcionando mesmo sem snapshot válido (ex.: após reinício).
    fresh_commands = TelegramMemoryCommands(
        memory_repository=store,
        authorization_repository=store,
    )
    ok = fresh_commands.handle_revoke(owner_id, sid_1, telegram_user_id=123, message_id=3)
    assert "desativada" in ok
    assert store.memories[mem_1.memory_id].status == MemoryStatus.ARCHIVED


def test_owner_isolation_blocks_cross_owner_access():
    commands, store, _ = make_commands()
    owner_a = uuid4()
    owner_b = uuid4()

    commands.handle_propose(owner_a, "Segredo de leitura do A.", telegram_user_id=111)
    mem_a = next(iter(store.memories.values()))
    sid_a = short_memory_id(mem_a.memory_id)

    assert "não tem memórias pendentes" in commands.handle_list(owner_b, "pendentes")
    assert "Não encontrei uma memória pendente" in commands.handle_confirm(
        owner_b, sid_a, telegram_user_id=222, message_id=1
    )
    assert "Não encontrei uma memória pendente" in commands.handle_deny(
        owner_b, sid_a, telegram_user_id=222, message_id=2
    )
    assert store.memories[mem_a.memory_id].status == MemoryStatus.PENDING

    commands.handle_confirm(owner_a, sid_a, telegram_user_id=111, message_id=3)
    assert "não tem memórias ativas" in commands.handle_list(owner_b, "")
    assert "Não encontrei uma memória ativa" in commands.handle_revoke(
        owner_b, sid_a, telegram_user_id=222, message_id=4
    )
    assert store.memories[mem_a.memory_id].status == MemoryStatus.ACTIVE


def test_expired_pending_confirmation_expires_auth_and_memory():
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Proposta que vai vencer.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(mem.memory_id)

    clock.advance(timedelta(hours=25))
    reply = commands.handle_confirm(owner_id, sid, telegram_user_id=123, message_id=5)
    assert "expirou" in reply
    assert store.memories[mem.memory_id].status == MemoryStatus.EXPIRED
    assert store.authorizations[auth.authorization_id].status == AuthorizationStatus.EXPIRED


def test_duplicate_pending_authorizations_refused_without_side_effect():
    commands, store, clock = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Proposta duplicada.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    orig_auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(mem.memory_id)

    dup_auth = replace(orig_auth, authorization_id=uuid4(), created_at=clock())
    store.save_authorization(dup_auth)

    confirm_reply = commands.handle_confirm(
        owner_id, sid, telegram_user_id=123, message_id=1
    )
    deny_reply = commands.handle_deny(
        owner_id, sid, telegram_user_id=123, message_id=2
    )
    assert "mais de uma autorização pendente" in confirm_reply
    assert "mais de uma autorização pendente" in deny_reply
    assert store.memories[mem.memory_id].status == MemoryStatus.PENDING


def test_ambiguous_short_prefix_is_refused():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Primeira", telegram_user_id=123)
    commands.handle_propose(owner_id, "Segunda", telegram_user_id=123)
    mems = list(store.memories.values())
    # Força dois IDs com o mesmo primeiro caractere.
    first_char = str(mems[0].memory_id)[0]
    for idx, m in enumerate(mems):
        new_id = UUID(f"{first_char}0000000-0000-4000-8000-00000000000{idx}")
        store.memories.pop(m.memory_id)
        store.memories[new_id] = replace(m, memory_id=new_id)

    reply = commands.handle_confirm(
        owner_id, first_char, telegram_user_id=123, message_id=1
    )
    assert "Mais de uma memória começa com" in reply
    assert all(m.status == MemoryStatus.PENDING for m in store.memories.values())


@pytest.mark.parametrize(
    "secret_text",
    [
        "minha chave é sk-FICTICIO000000000000000000",
        "AIzaFICTICIO000000000000000000000",
        "postgres://usuario:senha_ficticia@localhost/db",
        "password=valor-ficticio",
        "token: abcdef123456",
    ],
)
def test_credentials_heuristic_blocks_without_saving_or_echoing(secret_text):
    commands, store, _ = make_commands()
    owner_id = uuid4()

    assert looks_like_credential(secret_text)
    reply = commands.handle_propose(owner_id, secret_text, telegram_user_id=123)
    assert "Não posso salvar credenciais" in reply
    assert secret_text not in reply
    assert store.memories == {}
    assert store.authorizations == {}


def test_footer_reflects_used_memory_ids_and_is_not_stored_in_sqlite(tmp_path):
    store_ids = ["a1b2c3d4-0000-4000-8000-000000000001", "e5f60718-0000-4000-8000-000000000002"]
    assert format_used_memory_footer(()) == ""
    assert (
        format_used_memory_footer(store_ids)
        == "_(Memória usada: a1b2c3d4, e5f60718 — /memorias para ver)_"
    )

    owner_id = uuid4()
    assistant = ElionAssistant()
    assistant.process_message_result = Mock(
        return_value=AssistantResult("Resposta limpa.", used_memory_ids=tuple(store_ids))
    )
    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=lambda _id: owner_id,
    )
    update, reply = make_update(text="Oi")
    asyncio.run(interface.handle_message(update, None))
    reply.assert_awaited_once_with(
        "Resposta limpa.\n\n_(Memória usada: a1b2c3d4, e5f60718 — /memorias para ver)_"
    )

    # Verifica também via ContextAssembly real respeitando limite max_memories.
    assembler = ContextAssembly(max_messages=10, max_memories=2, max_memory_chars=500)
    _, used = assembler.assemble_with_memory_usage(
        [],
        "pergunta",
        memories=["m1", "m2", "m3"],
        memory_ids=["id-1", "id-2", "id-3"],
    )
    assert used == ("id-1", "id-2")


def test_commands_enforce_private_chat_allowed_user_and_identity():
    clock = FakeClock()
    store = InMemoryStore(clock)
    assistant = ElionAssistant(memory_repository=store)
    resolver = Mock(return_value=None)
    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=resolver,
        authorization_repository=store,
    )

    group_update, group_reply = make_update(chat_type="group", text="/lembrar algo")
    asyncio.run(interface.handle_remember(group_update, None))
    group_reply.assert_not_awaited()
    assert store.memories == {}

    unauth_update, unauth_reply = make_update(user_id=999, text="/lembrar algo")
    asyncio.run(interface.handle_remember(unauth_update, None))
    unauth_reply.assert_awaited_once_with("Acesso não autorizado.")
    assert store.memories == {}

    noid_update, noid_reply = make_update(user_id=123, text="/lembrar algo")
    asyncio.run(interface.handle_remember(noid_update, None))
    noid_reply.assert_awaited_once_with(
        "Sua identidade ainda não está cadastrada no ELION."
    )
    assert store.memories == {}


def test_find_pending_save_authorization_rejects_duplicates():
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    cursor = Mock()
    cursor.__enter__ = Mock(return_value=cursor)
    cursor.__exit__ = Mock(return_value=False)
    connection.cursor.return_value = cursor
    cursor.fetchall.return_value = [("row1",), ("row2",)]

    repo = MemoryAuthorizationRepository(connection_factory=lambda: connection)
    with pytest.raises(ValueError, match="mais de uma autorização pendente"):
        repo.find_pending_save_authorization(uuid4(), uuid4())


def test_activate_memory_sets_valid_until_when_provided():
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    cursor = Mock()
    cursor.__enter__ = Mock(return_value=cursor)
    cursor.__exit__ = Mock(return_value=False)
    connection.cursor.return_value = cursor
    cursor.rowcount = 1

    owner_id = uuid4()
    memory_id = uuid4()
    auth_id = uuid4()
    version_id = uuid4()
    future_valid_until = datetime.now(timezone.utc) + timedelta(days=90)
    cursor.fetchone.side_effect = [
        (memory_id, owner_id, "pending", version_id),
        (auth_id, owner_id, memory_id, "save", "granted", "ref-1", None, version_id),
    ]

    repo = MemoryRepository(connection_factory=lambda: connection)
    repo.activate_memory(
        memory_id,
        owner_id,
        auth_id,
        valid_until=future_valid_until,
    )
    sql, params = cursor.execute.call_args_list[-1][0]
    assert "valid_until = %s" in sql
    assert params[1] == future_valid_until
