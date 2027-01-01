import asyncio
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta, timezone
import logging
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID, uuid4

import pytest

from elion.core.assistant import ElionAssistant
from elion.core.context.assembly import ContextAssembly
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.execution.metadata import AssistantResult
from elion.core.memory.authorization_repository import (
    MemoryAuthorizationRepository,
)
from elion.core.memory.enums import (
    AuthorizationOperation,
    AuthorizationStatus,
    MemoryStatus,
    SensitivityLevel,
)
from elion.core.memory.repository import MemoryRepository
from elion.core.providers.base import BaseAIProvider, ProviderResult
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
        self.grant_calls = 0
        self.fail_activate: Exception | None = None
        self.fail_archive: Exception | None = None
        self.fail_expire_memory: Exception | None = None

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
        include_expired_active=False,
    ):
        result = []
        now = self.clock()
        for memory in self.memories.values():
            if memory.owner_id != owner_id:
                continue
            if memory.status not in statuses:
                continue
            if memory.sensitivity == SensitivityLevel.CREDENTIALS:
                continue
            if (
                not include_expired_active
                and memory.status == MemoryStatus.ACTIVE
                and memory.valid_until is not None
                and memory.valid_until <= now
            ):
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
                include_expired_active=False,
            )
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

    def find_save_authorization_by_status(self, owner_id, resource_id, status):
        matches = [
            auth
            for auth in self.authorizations.values()
            if auth.owner_id == owner_id
            and auth.resource_id == resource_id
            and auth.operation == AuthorizationOperation.SAVE
            and auth.status == status
        ]
        if not matches:
            return None
        matches.sort(key=lambda a: (a.created_at, str(a.authorization_id)), reverse=True)
        return matches[0]

    def update_pending_target_version(
        self,
        authorization_id,
        owner_id,
        target_version_id,
    ):
        auth = self.authorizations[authorization_id]
        assert auth.owner_id == owner_id
        assert auth.operation == AuthorizationOperation.SAVE
        assert auth.status == AuthorizationStatus.PENDING
        updated = replace(auth, target_version_id=target_version_id)
        self.authorizations[authorization_id] = updated
        return updated

    def grant_authorization(
        self,
        authorization_id,
        owner_id,
        confirmation_reference,
        *,
        target_version_id,
    ):
        self.grant_calls += 1
        auth = self.authorizations[authorization_id]
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.PENDING
        assert auth.target_version_id == target_version_id
        updated = replace(
            auth,
            status=AuthorizationStatus.GRANTED,
            confirmation_reference=confirmation_reference,
            target_version_id=target_version_id,
            granted_at=self.clock(),
        )
        self.authorizations[authorization_id] = updated
        return updated

    def revoke_authorization(self, authorization_id, owner_id):
        auth = self.authorizations[authorization_id]
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.GRANTED
        updated = replace(
            auth,
            status=AuthorizationStatus.REVOKED,
            revoked_at=self.clock(),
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
        if self.fail_activate is not None:
            raise self.fail_activate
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
        if self.fail_archive is not None:
            raise self.fail_archive
        memory = self.memories[memory_id]
        auth = self.authorizations[authorization_id]
        assert memory.owner_id == owner_id
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.DENIED
        self.memories[memory_id] = replace(memory, status=MemoryStatus.ARCHIVED)

    def archive_revoked_pending_memory(self, memory_id, owner_id, authorization_id):
        if self.fail_archive is not None:
            raise self.fail_archive
        memory = self.memories[memory_id]
        auth = self.authorizations[authorization_id]
        assert memory.owner_id == owner_id
        assert auth.owner_id == owner_id
        assert auth.status == AuthorizationStatus.REVOKED
        self.memories[memory_id] = replace(memory, status=MemoryStatus.ARCHIVED)

    def expire_memory(self, memory_id, owner_id, authorization_id):
        if self.fail_expire_memory is not None:
            raise self.fail_expire_memory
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


class EchoProvider(BaseAIProvider):
    provider_name = "echo-test"
    model_name = "echo"

    def __init__(self):
        self.seen_messages: list[list[dict[str, str]]] = []

    def generate_response(self, message):
        return f"eco: {message}"

    def generate_conversation_result(self, messages):
        self.seen_messages.append(messages)
        return ProviderResult(response="Resposta do modelo.")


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


def test_propose_creates_pending_with_target_version_and_never_activates():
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
    assert auth.target_version_id == memory.current_version_id
    assert auth.expires_at == clock() + timedelta(hours=24)
    assert store.list_active_memories(owner_id) == []
    assert short_memory_id(memory.memory_id) in reply
    assert "Prefiro respostas curtas." in reply
    assert "Ignorar mantém pendente" in reply


def test_confirm_survives_restart_requires_target_version_and_rebinds_only_on_redisplay():
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Versão original.", telegram_user_id=123)
    memory = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(memory.memory_id)

    # Troca a versão enquanto pending e simula reinício (nova instância sem cache).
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
    restarted = TelegramMemoryCommands(
        memory_repository=store,
        authorization_repository=store,
        clock=clock,
    )

    rejected = restarted.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=10,
    )
    assert "mudou desde a última exibição" in rejected
    assert "Versão alterada." in rejected
    assert store.memories[memory.memory_id].status == MemoryStatus.PENDING
    assert store.authorizations[auth.authorization_id].target_version_id == new_version_id

    activated = restarted.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=11,
    )
    assert "ativada" in activated
    assert store.memories[memory.memory_id].status == MemoryStatus.ACTIVE
    assert store.authorizations[auth.authorization_id].target_version_id == new_version_id


def test_confirm_refuses_pending_authorization_without_target_version():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Proposta sem alvo.", telegram_user_id=123)
    memory = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    store.authorizations[auth.authorization_id] = replace(auth, target_version_id=None)

    reply = commands.handle_confirm(
        owner_id,
        short_memory_id(memory.memory_id),
        telegram_user_id=123,
        message_id=1,
    )
    assert "não está vinculada a uma versão" in reply
    assert store.memories[memory.memory_id].status == MemoryStatus.PENDING
    assert store.authorizations[auth.authorization_id].status == AuthorizationStatus.PENDING


def test_sensitive_flag_accepts_case_whitespace_and_rejects_malformed_flag():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    bad = commands.handle_propose(
        owner_id,
        "--sensivl texto qualquer",
        telegram_user_id=123,
    )
    assert "Opção desconhecida" in bad
    assert store.memories == {}

    ok = commands.handle_propose(
        owner_id,
        "--SENSIVEL\t  Dado sensível fictício.",
        telegram_user_id=123,
    )
    memory = next(iter(store.memories.values()))
    assert memory.sensitivity == SensitivityLevel.SENSITIVE
    assert "SIM, SALVAR" in ok


def test_sensitive_90_days_from_activation_visible_when_expired_and_revocable():
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    commands.handle_propose(
        owner_id,
        "--sensivel Informação pessoal fictícia.",
        telegram_user_id=123,
    )
    memory = next(iter(store.memories.values()))
    sid = short_memory_id(memory.memory_id)

    clock.advance(timedelta(hours=10))
    activation_time = clock()
    commands.handle_confirm(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=2,
        sensitive_phrase_used=True,
    )
    active = store.memories[memory.memory_id]
    assert active.valid_until == activation_time + timedelta(
        days=SENSITIVE_REVALIDATION_DAYS
    )

    # Após 90 dias: sai de list_active_memories, aparece como expirada em /memorias
    # e continua revogável com SIM, EXCLUIR.
    clock.advance(timedelta(days=91))
    assert store.list_active_memories(owner_id) == []
    listing = commands.handle_list(owner_id, "")
    assert sid in listing
    assert "Expirada" in listing
    assert "revalidação fora desta fatia" in listing

    revoked = commands.handle_revoke(
        owner_id,
        sid,
        telegram_user_id=123,
        message_id=3,
        sensitive_phrase_used=True,
    )
    assert "desativada" in revoked
    assert store.memories[memory.memory_id].status == MemoryStatus.ARCHIVED


def test_sensitive_phrases_via_telegram_handler_and_owner_isolation():
    clock = FakeClock()
    store = InMemoryStore(clock)
    owner_a = uuid4()
    owner_b = uuid4()
    identities = {"111": owner_a, "222": owner_b}
    resolver = Mock(side_effect=identities.get)
    assistant = ElionAssistant(memory_repository=store)
    assistant.process_message_result = Mock(return_value=AssistantResult("eco"))

    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({111, 222}),
        identity_resolver=resolver,
        authorization_repository=store,
    )
    interface.memory_commands._clock = clock

    p_update, p_reply = make_update(
        user_id=111, text="/lembrar --sensivel Nota sensível A", message_id=1
    )
    asyncio.run(interface.handle_remember(p_update, None))
    memory = next(iter(store.memories.values()))
    sid = short_memory_id(memory.memory_id)
    assert f"SIM, SALVAR {sid}" in p_reply.await_args.args[0]

    # Dono B tenta frase exata com ID do dono A: não ativa, não vai ao LLM e resolve 1 vez.
    resolver.reset_mock()
    b_confirm, b_reply = make_update(user_id=222, text=f"SIM, SALVAR {sid}", message_id=2)
    asyncio.run(interface.handle_message(b_confirm, None))
    assert resolver.call_count == 1
    assert "Não encontrei" in b_reply.await_args.args[0]
    assert store.memories[memory.memory_id].status == MemoryStatus.PENDING
    assistant.process_message_result.assert_not_called()

    # Dono A envia frase exata: ativa sem chamar o LLM e resolve 1 vez.
    resolver.reset_mock()
    a_confirm, a_reply = make_update(user_id=111, text=f"SIM, SALVAR {sid}", message_id=3)
    asyncio.run(interface.handle_message(a_confirm, None))
    assert resolver.call_count == 1
    assert "ativada" in a_reply.await_args.args[0]
    assert store.memories[memory.memory_id].status == MemoryStatus.ACTIVE
    assistant.process_message_result.assert_not_called()

    # Dono B tenta SIM, EXCLUIR com ID do dono A.
    resolver.reset_mock()
    b_revoke, b_rev_reply = make_update(user_id=222, text=f"SIM, EXCLUIR {sid}", message_id=4)
    asyncio.run(interface.handle_message(b_revoke, None))
    assert resolver.call_count == 1
    assert "Não encontrei" in b_rev_reply.await_args.args[0]
    assert store.memories[memory.memory_id].status == MemoryStatus.ACTIVE

    # Dono A revoga com frase exata.
    resolver.reset_mock()
    a_revoke, a_rev_reply = make_update(user_id=111, text=f"SIM, EXCLUIR {sid}", message_id=5)
    asyncio.run(interface.handle_message(a_revoke, None))
    assert resolver.call_count == 1
    assert "desativada" in a_rev_reply.await_args.args[0]
    assert store.memories[memory.memory_id].status == MemoryStatus.ARCHIVED
    assistant.process_message_result.assert_not_called()


def test_expiration_24h_on_list_pending_deny_and_timezone_boundary():
    brt = timezone(timedelta(hours=-3))
    start = (datetime.now(timezone.utc) - timedelta(hours=48)).astimezone(brt)
    clock = FakeClock(start=start)
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Pendência 1.", telegram_user_id=123)
    mem_1 = next(iter(store.memories.values()))
    auth_1 = next(iter(store.authorizations.values()))
    sid_1 = short_memory_id(mem_1.memory_id)

    # Exatamente 24h depois em UTC: deve expirar no /memorias pendentes.
    clock.now = (start + timedelta(hours=24)).astimezone(timezone.utc)
    listing = commands.handle_list(owner_id, "pendentes")
    assert "não tem memórias pendentes" in listing
    assert store.authorizations[auth_1.authorization_id].status == AuthorizationStatus.EXPIRED
    assert store.memories[mem_1.memory_id].status == MemoryStatus.EXPIRED

    # Nova pendência vencida: /recusar deve marcar expired (nunca denied/archived).
    commands.handle_propose(owner_id, "Pendência 2.", telegram_user_id=123)
    mem_2 = [m for m in store.memories.values() if m.memory_id != mem_1.memory_id][0]
    auth_2 = [a for a in store.authorizations.values() if a.resource_id == mem_2.memory_id][0]
    sid_2 = short_memory_id(mem_2.memory_id)
    clock.advance(timedelta(hours=24))
    deny_reply = commands.handle_deny(owner_id, sid_2, telegram_user_id=123, message_id=9)
    assert "expirou" in deny_reply
    assert store.authorizations[auth_2.authorization_id].status == AuthorizationStatus.EXPIRED
    assert store.memories[mem_2.memory_id].status == MemoryStatus.EXPIRED


def test_partial_failure_compensation_and_explicit_errors():
    # Confirmação: grant OK, activate falha -> compensa revogando autorização.
    commands, store, _ = make_commands()
    owner_id = uuid4()
    commands.handle_propose(owner_id, "Vai falhar ao ativar.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    store.fail_activate = RuntimeError("db down")
    reply = commands.handle_confirm(
        owner_id, short_memory_id(mem.memory_id), telegram_user_id=123, message_id=1
    )
    assert "revogada automaticamente" in reply
    assert store.authorizations[auth.authorization_id].status == AuthorizationStatus.REVOKED
    assert store.memories[mem.memory_id].status == MemoryStatus.PENDING

    # Recusa: deny OK, archive falha -> erro explícito e retomada idempotente ao repetir.
    commands2, store2, _ = make_commands()
    commands2.handle_propose(owner_id, "Vai falhar ao arquivar.", telegram_user_id=123)
    mem2 = next(iter(store2.memories.values()))
    sid2 = short_memory_id(mem2.memory_id)
    store2.fail_archive = RuntimeError("db down")
    deny_reply = commands2.handle_deny(
        owner_id, sid2, telegram_user_id=123, message_id=2
    )
    assert "recusa" in deny_reply.lower()
    assert "não foi possível arquivar" in deny_reply
    assert store2.memories[mem2.memory_id].status == MemoryStatus.PENDING

    store2.fail_archive = None
    resumed_deny = commands2.handle_deny(
        owner_id, sid2, telegram_user_id=123, message_id=3
    )
    assert "recusada e arquivada" in resumed_deny
    assert store2.memories[mem2.memory_id].status == MemoryStatus.ARCHIVED

    # Expiração: expire_authorization OK, expire_memory falha -> erro explícito e retomada.
    commands3, store3, clock3 = make_commands()
    commands3.handle_propose(owner_id, "Vai falhar ao expirar.", telegram_user_id=123)
    mem3 = next(iter(store3.memories.values()))
    sid3 = short_memory_id(mem3.memory_id)
    store3.fail_expire_memory = RuntimeError("db down")
    clock3.advance(timedelta(hours=25))
    exp_reply = commands3.handle_confirm(
        owner_id, sid3, telegram_user_id=123, message_id=4
    )
    assert "não foi possível concluir a expiração" in exp_reply
    assert store3.memories[mem3.memory_id].status == MemoryStatus.PENDING

    store3.fail_expire_memory = None
    resumed_exp = commands3.handle_confirm(
        owner_id, sid3, telegram_user_id=123, message_id=5
    )
    assert "expirou" in resumed_exp
    assert store3.memories[mem3.memory_id].status == MemoryStatus.EXPIRED


def test_memories_detail_and_8_digit_numeric_short_id_vs_index():
    commands, store, _ = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Memória numérica.", telegram_user_id=123)
    orig_mem = next(iter(store.memories.values()))
    numeric_id = UUID("12345678-0000-4000-8000-000000000001")
    store.memories.pop(orig_mem.memory_id)
    store.memories[numeric_id] = replace(orig_mem, memory_id=numeric_id)
    orig_auth = next(iter(store.authorizations.values()))
    store.authorizations[orig_auth.authorization_id] = replace(
        orig_auth, resource_id=numeric_id
    )

    detail = commands.handle_list(owner_id, "12345678")
    assert "Detalhe da memória" in detail
    assert "12345678" in detail
    assert "Memória numérica." in detail

    commands.handle_confirm(owner_id, "12345678", telegram_user_id=123, message_id=1)
    commands.handle_list(owner_id, "")

    # Menos de 8 dígitos é índice de lista; 8 dígitos é ID curto mesmo sem snapshot.
    fresh = TelegramMemoryCommands(
        memory_repository=store,
        authorization_repository=store,
    )
    by_idx = fresh.handle_revoke(owner_id, "1", telegram_user_id=123, message_id=2)
    assert "Rode /memorias novamente" in by_idx
    by_short_id = fresh.handle_revoke(owner_id, "12345678", telegram_user_id=123, message_id=3)
    assert "desativada" in by_short_id
    assert store.memories[numeric_id].status == MemoryStatus.ARCHIVED


def test_duplicate_pending_authorizations_refused_without_side_effect():
    commands, store, clock = make_commands()
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Proposta duplicada.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    orig_auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(mem.memory_id)
    store.save_authorization(replace(orig_auth, authorization_id=uuid4(), created_at=clock()))

    assert "mais de uma autorização pendente" in commands.handle_confirm(
        owner_id, sid, telegram_user_id=123, message_id=1
    )
    assert "mais de uma autorização pendente" in commands.handle_deny(
        owner_id, sid, telegram_user_id=123, message_id=2
    )
    assert store.memories[mem.memory_id].status == MemoryStatus.PENDING


@pytest.mark.parametrize(
    "secret_text",
    [
        "Bearer eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcDEF1234567890",
        "Bearer opaque_token_ficticio_123456",
        "chave AWS AKIAIOSFODNN7EXAMPLE",
        "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiIxMjM0NTY3ODkwIn0.abcDEF1234567890",
        "-----BEGIN PRIVATE KEY-----",
        "xoxb-1234567890-1234567890-abcdef1234",
        "sk_" + "live_" + "FICTICIO0000000000000000",
        "sk-FICTICIO000000000000000000",
        "AIzaFICTICIO000000000000000000000",
        "postgres://usuario:senha_ficticia@localhost/db",
        "password=S3nhaFicticia!2027",
        "senha: minha_senha_super_longa_ficticia",
        "token: abcdef123456",
        "secret: X9k2mP4qR8tV",
        "api_key=chaveficticialonga123",
    ],
)
def test_credentials_heuristic_blocks_without_saving_echoing_or_logging(
    secret_text,
    caplog,
):
    commands, store, _ = make_commands()
    owner_id = uuid4()

    with caplog.at_level(logging.DEBUG):
        assert looks_like_credential(secret_text)
        reply = commands.handle_propose(owner_id, secret_text, telegram_user_id=123)

    assert "Não posso salvar credenciais" in reply
    assert secret_text not in reply
    assert secret_text not in caplog.text
    assert store.memories == {}
    assert store.authorizations == {}


@pytest.mark.parametrize(
    "normal_text",
    [
        "token: curto",
        "senha: fictícia",
        "Lembrar de revisar o relatório semanal.",
    ],
)
def test_credentials_heuristic_allows_normal_text(normal_text):
    assert not looks_like_credential(normal_text)


def test_revoked_memory_removed_from_next_turn_and_footer_not_in_sqlite(tmp_path):
    clock = FakeClock()
    store = InMemoryStore(clock)
    owner_id = uuid4()
    provider = EchoProvider()
    storage = SQLiteConversationStorage(str(tmp_path / "telegram_mem.db"))
    with closing(SessionManager(storage=storage)) as manager:
        assistant = ElionAssistant(
            provider=provider,
            session_manager=manager,
            memory_repository=store,
        )
        interface = TelegramInterface(
            assistant=assistant,
            allowed_user_ids=frozenset({123}),
            identity_resolver=lambda _id: owner_id,
            authorization_repository=store,
        )
        interface.memory_commands._clock = clock

        # Propõe e ativa memória.
        asyncio.run(
            interface.handle_remember(
                make_update(text="/lembrar Prefiro respostas diretas.", message_id=1)[0],
                None,
            )
        )
        mem = next(iter(store.memories.values()))
        sid = short_memory_id(mem.memory_id)
        asyncio.run(
            interface.handle_confirm(
                make_update(text=f"/confirmar {sid}", message_id=2)[0],
                None,
            )
        )

        # Turno 1: memória entra no contexto e aparece rodapé na resposta.
        u1, r1 = make_update(text="Oi", message_id=3)
        asyncio.run(interface.handle_message(u1, None))
        assert "Prefiro respostas diretas." in provider.seen_messages[0][0]["content"]
        assert f"_(Memória usada: {sid} — /memorias para ver)_" in r1.await_args.args[0]

        # Histórico SQLite real não contém o texto da memória nem o rodapé.
        session = manager.get_or_create_main_session(str(owner_id))
        history_text = " ".join(
            item.content for item in manager.get_history(str(owner_id), session.session_id)
        )
        assert "Prefiro respostas diretas." not in history_text
        assert "Memória usada:" not in history_text

        # Revoga e verifica que no turno 2 a memória não entra mais no contexto.
        asyncio.run(
            interface.handle_revoke(
                make_update(text=f"/revogar {sid}", message_id=4)[0],
                None,
            )
        )
        u2, r2 = make_update(text="E agora?", message_id=5)
        asyncio.run(interface.handle_message(u2, None))
        assert all(
            "Prefiro respostas diretas." not in msg["content"]
            for msg in provider.seen_messages[1]
        )
        assert "Memória usada:" not in r2.await_args.args[0]


@pytest.mark.parametrize(
    "handler_name,text",
    [
        ("handle_remember", "/lembrar algo"),
        ("handle_confirm", "/confirmar a1b2c3d4"),
        ("handle_deny", "/recusar a1b2c3d4"),
        ("handle_memories", "/memorias"),
        ("handle_revoke", "/revogar a1b2c3d4"),
        ("handle_message", "SIM, SALVAR a1b2c3d4"),
        ("handle_message", "SIM, EXCLUIR a1b2c3d4"),
    ],
)
def test_all_commands_and_phrases_enforce_gate(handler_name, text):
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
    handler = getattr(interface, handler_name)

    g_up, g_rep = make_update(chat_type="group", text=text)
    asyncio.run(handler(g_up, None))
    g_rep.assert_not_awaited()

    u_up, u_rep = make_update(user_id=999, text=text)
    asyncio.run(handler(u_up, None))
    u_rep.assert_awaited_once_with("Acesso não autorizado.")

    n_up, n_rep = make_update(user_id=123, text=text)
    asyncio.run(handler(n_up, None))
    n_rep.assert_awaited_once_with(
        "Sua identidade ainda não está cadastrada no ELION."
    )
    assert store.memories == {}


def test_find_pending_save_authorization_sql_filters_and_duplicates():
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    cursor = Mock()
    cursor.__enter__ = Mock(return_value=cursor)
    cursor.__exit__ = Mock(return_value=False)
    connection.cursor.return_value = cursor
    cursor.fetchall.return_value = [("row1",), ("row2",)]

    owner_id = uuid4()
    resource_id = uuid4()
    repo = MemoryAuthorizationRepository(connection_factory=lambda: connection)
    with pytest.raises(ValueError, match="mais de uma autorização pendente"):
        repo.find_pending_save_authorization(owner_id, resource_id)

    sql, params = cursor.execute.call_args[0]
    assert "WHERE owner_id = %s" in sql
    assert "AND resource_id = %s" in sql
    assert "AND operation = 'save'" in sql
    assert "AND status = 'pending'" in sql
    assert "LIMIT 2" in sql
    assert params == (owner_id, resource_id)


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


def test_redisplay_updates_target_only_after_telegram_delivery():
    clock = FakeClock()
    store = InMemoryStore(clock)
    owner_id = uuid4()
    assistant = ElionAssistant(memory_repository=store)
    interface = TelegramInterface(
        assistant=assistant,
        allowed_user_ids=frozenset({123}),
        identity_resolver=lambda _id: owner_id,
        authorization_repository=store,
    )
    interface.memory_commands._clock = clock

    p_up, _ = make_update(text="/lembrar Versão 1.", message_id=1)
    asyncio.run(interface.handle_remember(p_up, None))
    mem = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    old_version_id = mem.current_version_id
    sid = short_memory_id(mem.memory_id)

    # Muda para v2 enquanto pending.
    new_version_id = uuid4()
    old_version = store.versions[old_version_id]
    store.versions[new_version_id] = replace(
        old_version,
        version_id=new_version_id,
        version_number=2,
        content="Versão 2.",
    )
    store.memories[mem.memory_id] = replace(mem, current_version_id=new_version_id)

    # 1º /confirmar: falha no envio da reexibição -> alvo permanece em v1.
    fail_up, fail_reply = make_update(text=f"/confirmar {sid}", message_id=2)
    fail_reply.side_effect = RuntimeError("telegram send failed")
    asyncio.run(interface.handle_confirm(fail_up, None))
    assert store.authorizations[auth.authorization_id].target_version_id == old_version_id
    assert store.memories[mem.memory_id].status == MemoryStatus.PENDING

    # 2º /confirmar: envio funciona -> reexibe v2 e só então atualiza alvo para v2.
    redisplay_up, redisplay_reply = make_update(text=f"/confirmar {sid}", message_id=3)
    asyncio.run(interface.handle_confirm(redisplay_up, None))
    assert "Versão 2." in redisplay_reply.await_args.args[0]
    assert store.memories[mem.memory_id].status == MemoryStatus.PENDING
    assert store.authorizations[auth.authorization_id].target_version_id == new_version_id

    # 3º /confirmar: ativa v2.
    ok_up, ok_reply = make_update(text=f"/confirmar {sid}", message_id=4)
    asyncio.run(interface.handle_confirm(ok_up, None))
    assert "ativada" in ok_reply.await_args.args[0]
    assert store.memories[mem.memory_id].status == MemoryStatus.ACTIVE
    assert store.authorizations[auth.authorization_id].target_version_id == new_version_id


def test_detail_of_expired_pending_expires_auth_and_memory():
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Vai vencer no detalhe.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(mem.memory_id)

    clock.advance(timedelta(hours=25))
    detail = commands.handle_list(owner_id, sid)
    assert "expirou" in detail
    assert store.authorizations[auth.authorization_id].status == AuthorizationStatus.EXPIRED
    assert store.memories[mem.memory_id].status == MemoryStatus.EXPIRED


def test_resume_granted_pending_activates_without_regrant_and_checks_guards():
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    # Caso 1: granted válida + memória pending -> retoma ativação sem chamar grant de novo.
    commands.handle_propose(owner_id, "Memória já concedida.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(mem.memory_id)
    store.authorizations[auth.authorization_id] = replace(
        auth,
        status=AuthorizationStatus.GRANTED,
        confirmation_reference="ref-previa",
        granted_at=clock(),
    )

    listing = commands.handle_list(owner_id, "pendentes")
    assert "Confirmação registrada (ativação pendente)" in listing

    reply = commands.handle_confirm(owner_id, sid, telegram_user_id=123, message_id=2)
    assert "ativada" in reply
    assert store.grant_calls == 0
    assert store.memories[mem.memory_id].status == MemoryStatus.ACTIVE

    # Caso 2: granted com target_version_id divergente -> recusa sem ativar.
    commands.handle_propose(owner_id, "Versão divergente.", telegram_user_id=123)
    mem2 = [m for m in store.memories.values() if m.memory_id != mem.memory_id][0]
    auth2 = [a for a in store.authorizations.values() if a.resource_id == mem2.memory_id][0]
    sid2 = short_memory_id(mem2.memory_id)
    store.authorizations[auth2.authorization_id] = replace(
        auth2,
        status=AuthorizationStatus.GRANTED,
        confirmation_reference="ref-previa-2",
        granted_at=clock(),
        target_version_id=uuid4(),
    )
    div_reply = commands.handle_confirm(owner_id, sid2, telegram_user_id=123, message_id=3)
    assert "diverge da versão atual" in div_reply
    assert store.grant_calls == 0
    assert store.memories[mem2.memory_id].status == MemoryStatus.PENDING

    # Caso 3: granted com target_version_id NULL -> recusa sem ativar.
    store.authorizations[auth2.authorization_id] = replace(
        store.authorizations[auth2.authorization_id],
        target_version_id=None,
    )
    null_reply = commands.handle_confirm(owner_id, sid2, telegram_user_id=123, message_id=4)
    assert "não está vinculada a uma versão" in null_reply
    assert store.memories[mem2.memory_id].status == MemoryStatus.PENDING

    # Caso 4: granted expirada -> recusa sem ativar.
    store.authorizations[auth2.authorization_id] = replace(
        store.authorizations[auth2.authorization_id],
        target_version_id=mem2.current_version_id,
    )
    clock.advance(timedelta(hours=25))
    exp_reply = commands.handle_confirm(owner_id, sid2, telegram_user_id=123, message_id=5)
    assert "já expirou" in exp_reply
    assert store.memories[mem2.memory_id].status == MemoryStatus.PENDING


@pytest.mark.parametrize("trigger", ["confirm", "deny", "list"])
def test_resume_revoked_pending_archives_without_activating(trigger):
    clock = FakeClock()
    commands, store, _ = make_commands(clock)
    owner_id = uuid4()

    commands.handle_propose(owner_id, "Órfã revogada.", telegram_user_id=123)
    mem = next(iter(store.memories.values()))
    auth = next(iter(store.authorizations.values()))
    sid = short_memory_id(mem.memory_id)
    store.authorizations[auth.authorization_id] = replace(
        auth,
        status=AuthorizationStatus.REVOKED,
        confirmation_reference="ref-previa",
        granted_at=clock(),
        revoked_at=clock(),
    )

    if trigger == "confirm":
        reply = commands.handle_confirm(owner_id, sid, telegram_user_id=123, message_id=2)
        assert "arquivada" in reply
    elif trigger == "deny":
        reply = commands.handle_deny(owner_id, sid, telegram_user_id=123, message_id=2)
        assert "arquivada" in reply
    else:
        reply = commands.handle_list(owner_id, "pendentes")
        assert "não tem memórias pendentes" in reply

    assert store.memories[mem.memory_id].status == MemoryStatus.ARCHIVED
    assert store.list_active_memories(owner_id) == []


@pytest.mark.parametrize("bad_status", ["pending", "granted", "denied", "expired"])
def test_archive_revoked_pending_memory_rejects_other_auth_statuses(bad_status):
    connection = Mock()
    connection.__enter__ = Mock(return_value=connection)
    connection.__exit__ = Mock(return_value=False)
    cursor = Mock()
    cursor.__enter__ = Mock(return_value=cursor)
    cursor.__exit__ = Mock(return_value=False)
    connection.cursor.return_value = cursor

    owner_id = uuid4()
    memory_id = uuid4()
    auth_id = uuid4()
    version_id = uuid4()
    cursor.fetchone.side_effect = [
        (memory_id, owner_id, "pending", version_id),
        (auth_id, owner_id, memory_id, "save", bad_status, "ref-1", None, version_id),
    ]

    repo = MemoryRepository(connection_factory=lambda: connection)
    with pytest.raises(ValueError, match="revogada"):
        repo.archive_revoked_pending_memory(memory_id, owner_id, auth_id)
    assert cursor.execute.call_count == 2
