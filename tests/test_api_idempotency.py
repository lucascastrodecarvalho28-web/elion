"""Testes de idempotência do POST /chat (A.5.1)."""

import asyncio
from threading import Event
from unittest.mock import Mock
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.errors import ProviderConnectionError
from elion.core.execution.metadata import AssistantResult, ExecutionMetadata
from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.interfaces.api import chat as chat_routes
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import (
    AuthStorage,
    IDEMPOTENCY_IN_PROGRESS_TTL,
    IDEMPOTENCY_TTL,
)
from elion.interfaces.api.pairing import PairingRegistry
from test_api_auth import generate_key
from test_api_auth_routes import enroll, proof
from test_api_chat import body, post_chat


TIMEOUT = 5


@pytest.fixture
def anyio_backend():
    return "asyncio"


class FakeClock:
    def __init__(self, now=1000.0):
        self.now = now

    def __call__(self):
        return self.now


class CountingProvider(BaseAIProvider):
    provider_name = "counting"
    model_name = "counting-model"

    def __init__(self, handler=None):
        self.calls = 0
        self._handler = handler

    def generate_response(self, message: str) -> str:
        self.calls += 1
        if self._handler is not None:
            return self._handler(message)
        return f"Resposta: {message}"


def make_env(tmp_path, provider=None, clock=None, provider_timeout_seconds=None):
    storage = AuthStorage(tmp_path / "auth.db", clock=clock or FakeClock())
    registry = PairingRegistry(storage, uuid4())
    manager = SessionManager(storage=SQLiteConversationStorage(tmp_path / "conversations.db"))
    assistant = ElionAssistant(
        provider=provider or MockAIProvider(),
        session_manager=manager,
        provider_timeout_seconds=provider_timeout_seconds,
    )
    app = create_app(assistant, registry)
    return app, registry, assistant


@pytest.mark.anyio
async def test_request_id_obrigatorio_ou_invalido_recusado(tmp_path):
    app, registry, assistant = make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            for raw in (b'{"message":"oi"}', b'{"request_id":"nao-e-uuid","message":"oi"}'):
                headers = await proof(client, key, raw, device, path="/chat")
                response = await post_chat(client, headers, raw)
                assert response.status_code == 400
                assert response.headers["cache-control"] == "no-store"
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_reenvio_com_mesma_chave_e_corpo_devolve_cache_sem_rechamar_provedor(
    tmp_path, monkeypatch
):
    provider = CountingProvider()
    app, registry, assistant = make_env(tmp_path, provider=provider)
    spy = Mock(wraps=assistant.process_message_result)
    monkeypatch.setattr(assistant, "process_message_result", spy)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("Olá", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            headers2 = await proof(client, key, raw, device, path="/chat")
            second = await post_chat(client, headers2, raw)

            assert first.status_code == 200
            assert second.status_code == 200
            assert first.json() == second.json() == {"response": "Resposta: Olá"}
            assert second.headers["cache-control"] == "no-store"
            assert provider.calls == 1
            assert spy.call_count == 1
            user_id = str(registry.owner_id)
            session = assistant.session_manager.get_or_create_main_session(user_id)
            history = assistant.session_manager.get_history(user_id, session.session_id)
            assert [(message.role, message.content) for message in history] == [
                ("user", "Olá"),
                ("assistant", "Resposta: Olá"),
            ]
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_mesma_chave_com_corpo_diferente_retorna_409_sem_eco(tmp_path):
    provider = CountingProvider()
    app, registry, assistant = make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw1 = body("primeira", request_id=request_id)
            raw2 = body("marcador-ficticio-A51", request_id=request_id)

            headers1 = await proof(client, key, raw1, device, path="/chat")
            assert (await post_chat(client, headers1, raw1)).status_code == 200

            headers2 = await proof(client, key, raw2, device, path="/chat")
            conflict = await post_chat(client, headers2, raw2)
            assert conflict.status_code == 409
            assert conflict.headers["cache-control"] == "no-store"
            assert "marcador-ficticio-A51" not in conflict.text
            assert provider.calls == 1
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_reenvio_em_andamento_retorna_409_imediatamente(tmp_path):
    entered = Event()
    release = Event()

    def handle(message):
        entered.set()
        assert release.wait(TIMEOUT)
        return f"Resposta: {message}"

    provider = CountingProvider(handler=handle)
    app, registry, assistant = make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("demorada", request_id=request_id)
            headers1 = await proof(client, key, raw, device, path="/chat")
            headers2 = await proof(client, key, raw, device, path="/chat")

            first_task = asyncio.create_task(post_chat(client, headers1, raw))
            assert await asyncio.to_thread(entered.wait, TIMEOUT)

            in_progress = await asyncio.wait_for(post_chat(client, headers2, raw), TIMEOUT)
            assert in_progress.status_code == 409
            assert in_progress.headers["cache-control"] == "no-store"

            release.set()
            first = await asyncio.wait_for(first_task, TIMEOUT)
            assert first.status_code == 200
            assert provider.calls == 1
    finally:
        release.set()
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_falha_502_fica_em_cache_e_reenvio_nao_rechama_provedor(tmp_path):
    def fail(_message):
        raise ProviderConnectionError("marcador-ficticio-A51")

    provider = CountingProvider(handler=fail)
    app, registry, assistant = make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("oi", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            headers2 = await proof(client, key, raw, device, path="/chat")
            second = await post_chat(client, headers2, raw)

            assert first.status_code == 502
            assert second.status_code == 502
            assert first.json() == second.json() == {
                "code": "provider_unavailable",
                "detail": "Não foi possível obter resposta do provedor de IA.",
            }
            assert "marcador-ficticio-A51" not in second.text
            assert provider.calls == 1
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_erro_500_nao_fica_em_cache_e_libera_chave(tmp_path, monkeypatch):
    calls = 0

    def flaky(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            return AssistantResult("", ExecutionMetadata(status="success"))
        return AssistantResult("ok", ExecutionMetadata(status="success"))

    app, registry, assistant = make_env(tmp_path)
    monkeypatch.setattr(assistant, "process_message_result", flaky)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("oi", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            headers2 = await proof(client, key, raw, device, path="/chat")
            second = await post_chat(client, headers2, raw)

            assert first.status_code == 500
            assert second.status_code == 200
            assert second.json() == {"response": "ok"}
            assert calls == 2
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_chave_concluida_expira_e_reserva_em_andamento_nao_expira(tmp_path):
    clock = FakeClock(1000.0)
    provider = CountingProvider()
    app, registry, assistant = make_env(tmp_path, provider=provider, clock=clock)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("oi", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            assert (await post_chat(client, headers1, raw)).status_code == 200
            assert provider.calls == 1

            clock.now += IDEMPOTENCY_TTL + 1
            headers2 = await proof(client, key, raw, device, path="/chat")
            assert (await post_chat(client, headers2, raw)).status_code == 200
            assert provider.calls == 2

        orphan_id = uuid4()
        assert registry.storage.reserve_chat(registry.owner_id, orphan_id, b"\x00" * 32) == (
            "reserved",
            None,
            None,
        )
        assert registry.storage.reserve_chat(registry.owner_id, orphan_id, b"\x00" * 32) == (
            "conflict",
            None,
            None,
        )
        clock.now += IDEMPOTENCY_IN_PROGRESS_TTL + 1
        assert registry.storage.reserve_chat(registry.owner_id, orphan_id, b"\x00" * 32) == (
            "conflict",
            None,
            None,
        )
        clock.now += IDEMPOTENCY_TTL + 1
        assert registry.storage.reserve_chat(registry.owner_id, orphan_id, b"\x00" * 32) == (
            "conflict",
            None,
            None,
        )
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_reenvio_idempotente_conta_na_cota(tmp_path, monkeypatch):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    provider = CountingProvider()
    app, registry, assistant = make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("oi", request_id=uuid4())
            for _ in range(20):
                headers = await proof(client, key, raw, device, path="/chat")
                assert (await post_chat(client, headers, raw)).status_code == 200
            headers = await proof(client, key, raw, device, path="/chat")
            blocked = await post_chat(client, headers, raw)
            assert blocked.status_code == 429
            assert provider.calls == 1
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_execucao_acima_de_120_segundos_mantem_reserva_e_nao_aceita_outro_corpo(
    tmp_path,
):
    entered = Event()
    release = Event()

    def handle(message):
        entered.set()
        assert release.wait(TIMEOUT)
        return f"Resposta: {message}"

    clock = FakeClock(1000.0)
    provider = CountingProvider(handler=handle)
    app, registry, assistant = make_env(tmp_path, provider=provider, clock=clock)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("demorada", request_id=request_id)
            headers1 = await proof(client, key, raw, device, path="/chat")

            first_task = asyncio.create_task(post_chat(client, headers1, raw))
            assert await asyncio.to_thread(entered.wait, TIMEOUT)

            clock.now += IDEMPOTENCY_IN_PROGRESS_TTL + 1
            headers_same = await proof(client, key, raw, device, path="/chat")
            in_progress = await asyncio.wait_for(
                post_chat(client, headers_same, raw), TIMEOUT
            )
            assert in_progress.status_code == 409
            assert in_progress.headers["cache-control"] == "no-store"

            other_raw = body("outro corpo", request_id=request_id)
            headers_other = await proof(client, key, other_raw, device, path="/chat")
            conflict = await asyncio.wait_for(
                post_chat(client, headers_other, other_raw), TIMEOUT
            )
            assert conflict.status_code == 409
            assert provider.calls == 1

            release.set()
            first = await asyncio.wait_for(first_task, TIMEOUT)
            assert first.status_code == 200
            assert first.json() == {"response": "Resposta: demorada"}

            headers_replay = await proof(client, key, raw, device, path="/chat")
            replay = await post_chat(client, headers_replay, raw)
            assert replay.status_code == 200
            assert replay.json() == first.json()
            assert provider.calls == 1
            user_id = str(registry.owner_id)
            session = assistant.session_manager.get_or_create_main_session(user_id)
            history = assistant.session_manager.get_history(user_id, session.session_id)
            assert [(message.role, message.content) for message in history] == [
                ("user", "demorada"),
                ("assistant", "Resposta: demorada"),
            ]

            headers_other2 = await proof(client, key, other_raw, device, path="/chat")
            assert (
                await post_chat(client, headers_other2, other_raw)
            ).status_code == 409
    finally:
        release.set()
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_mesma_chave_de_proprietarios_diferentes_e_isolada(tmp_path, monkeypatch):
    storage = AuthStorage(tmp_path / "auth.db", clock=FakeClock())
    registry_a = PairingRegistry(storage, uuid4())
    registry_b = PairingRegistry(storage, uuid4())
    manager = SessionManager(storage=SQLiteConversationStorage(tmp_path / "conversations.db"))
    provider = CountingProvider()
    assistant = ElionAssistant(provider=provider, session_manager=manager)
    spy = Mock(wraps=assistant.process_message_result)
    monkeypatch.setattr(assistant, "process_message_result", spy)
    app_a = create_app(assistant, registry_a)
    app_b = create_app(assistant, registry_b)
    try:
        async with (
            AsyncClient(transport=ASGITransport(app=app_a), base_url="http://test") as client_a,
            AsyncClient(transport=ASGITransport(app=app_b), base_url="http://test") as client_b,
        ):
            key_a = generate_key()
            device_a = await enroll(client_a, registry_a, key_a)
            key_b = generate_key()
            device_b = await enroll(client_b, registry_b, key_b)
            request_id = uuid4()
            raw = body("Olá", request_id=request_id)

            headers_a = await proof(client_a, key_a, raw, device_a, path="/chat")
            first_a = await post_chat(client_a, headers_a, raw)
            headers_b = await proof(client_b, key_b, raw, device_b, path="/chat")
            first_b = await post_chat(client_b, headers_b, raw)

            assert first_a.status_code == first_b.status_code == 200
            assert provider.calls == 2
            assert spy.call_count == 2

            headers_a2 = await proof(client_a, key_a, raw, device_a, path="/chat")
            headers_b2 = await proof(client_b, key_b, raw, device_b, path="/chat")
            replay_a = await post_chat(client_a, headers_a2, raw)
            replay_b = await post_chat(client_b, headers_b2, raw)
            assert replay_a.status_code == replay_b.status_code == 200
            assert replay_a.json() == replay_b.json() == {"response": "Resposta: Olá"}
            assert provider.calls == 2
            assert spy.call_count == 2

            other_raw = body("outro", request_id=request_id)
            headers_a3 = await proof(client_a, key_a, other_raw, device_a, path="/chat")
            assert (await post_chat(client_a, headers_a3, other_raw)).status_code == 409
            assert provider.calls == 2

            for registry in (registry_a, registry_b):
                user_id = str(registry.owner_id)
                session = manager.get_or_create_main_session(user_id)
                history = manager.get_history(user_id, session.session_id)
                assert [(message.role, message.content) for message in history] == [
                    ("user", "Olá"),
                    ("assistant", "Resposta: Olá"),
                ]
    finally:
        manager.close()


def test_finalizacao_de_reserva_antiga_nao_sobrescreve_reserva_nova(tmp_path):
    storage = AuthStorage(tmp_path / "auth.db", clock=FakeClock())
    owner = uuid4()
    request_id = uuid4()
    body_hash = b"\x01" * 32
    assert storage.reserve_chat(
        owner, request_id, body_hash, reservation="antiga"
    ) == ("reserved", None, None)
    storage.release_chat(owner, request_id, reservation="antiga")
    assert storage.reserve_chat(
        owner, request_id, body_hash, reservation="nova"
    ) == ("reserved", None, None)

    storage.finish_chat(owner, request_id, 200, "resposta antiga", reservation="antiga")
    storage.release_chat(owner, request_id, reservation="antiga")
    assert storage.reserve_chat(owner, request_id, body_hash) == (
        "conflict",
        None,
        None,
    )

    storage.finish_chat(owner, request_id, 200, "resposta nova", reservation="nova")
    assert storage.reserve_chat(owner, request_id, body_hash) == (
        "replay",
        200,
        "resposta nova",
    )


@pytest.mark.anyio
async def test_reinicializacao_apos_historico_persistido_nao_reexecuta(tmp_path, monkeypatch):
    auth_path = tmp_path / "auth.db"
    conversations_path = tmp_path / "conversations.db"
    clock = FakeClock(1000.0)
    owner = uuid4()
    provider = CountingProvider()

    storage1 = AuthStorage(auth_path, clock=clock)
    registry1 = PairingRegistry(storage1, owner)
    manager1 = SessionManager(storage=SQLiteConversationStorage(conversations_path))
    assistant1 = ElionAssistant(provider=provider, session_manager=manager1)
    app1 = create_app(assistant1, registry1)
    user_id = str(owner)
    request_id = uuid4()
    raw = body("Olá", request_id=request_id)

    def crash_finish(*args, **kwargs):
        raise RuntimeError("marcador-ficticio-A51-crash")

    async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://test") as client1:
        key = generate_key()
        device = await enroll(client1, registry1, key)
        headers = await proof(client1, key, raw, device, path="/chat")
        monkeypatch.setattr(storage1, "finish_chat", crash_finish)
        crashed = await post_chat(client1, headers, raw)
        assert crashed.status_code == 500
        assert provider.calls == 1
        session = manager1.get_or_create_main_session(user_id)
        history = manager1.get_history(user_id, session.session_id)
        assert [(message.role, message.content) for message in history] == [
            ("user", "Olá"),
            ("assistant", "Resposta: Olá"),
        ]
    manager1.close()

    clock.now += IDEMPOTENCY_TTL + IDEMPOTENCY_IN_PROGRESS_TTL + 1
    storage2 = AuthStorage(auth_path, clock=clock)
    registry2 = PairingRegistry(storage2, owner)
    manager2 = SessionManager(storage=SQLiteConversationStorage(conversations_path))
    assistant2 = ElionAssistant(provider=provider, session_manager=manager2)
    spy = Mock(wraps=assistant2.process_message_result)
    monkeypatch.setattr(assistant2, "process_message_result", spy)
    app2 = create_app(assistant2, registry2)
    try:
        async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as client2:
            headers_same = await proof(client2, key, raw, device, path="/chat")
            resend = await post_chat(client2, headers_same, raw)
            assert resend.status_code == 409
            assert resend.headers["cache-control"] == "no-store"
            assert resend.json() == {"code": "conflict", "detail": "Requisição em conflito."}

            other_raw = body("outra", request_id=request_id)
            headers_other = await proof(client2, key, other_raw, device, path="/chat")
            assert (await post_chat(client2, headers_other, other_raw)).status_code == 409
            assert provider.calls == 1
            assert spy.call_count == 0

            session = manager2.get_or_create_main_session(user_id)
            history = manager2.get_history(user_id, session.session_id)
            assert [(message.role, message.content) for message in history] == [
                ("user", "Olá"),
                ("assistant", "Resposta: Olá"),
            ]

            clock.now += IDEMPOTENCY_TTL * 10
            headers_later = await proof(client2, key, raw, device, path="/chat")
            later = await post_chat(client2, headers_later, raw)
            assert later.status_code == 409
            assert provider.calls == 1
            assert spy.call_count == 0

            new_raw = body("nova", request_id=uuid4())
            headers_new = await proof(client2, key, new_raw, device, path="/chat")
            ok = await post_chat(client2, headers_new, new_raw)
            assert ok.status_code == 200
            assert provider.calls == 2
    finally:
        manager2.close()


@pytest.mark.anyio
async def test_excecao_apos_persistir_historico_preserva_reserva(tmp_path, monkeypatch):
    app, registry, assistant = make_env(tmp_path)
    calls = 0
    marker = "marcador-ficticio-A51-unknown"

    def persist_then_fail(message, user_id=None, owner_id=None):
        nonlocal calls
        calls += 1
        session = assistant.session_manager.get_or_create_main_session(user_id)
        assistant.session_manager.add_messages(
            user_id,
            session.session_id,
            [
                ConversationMessage(role="user", content=message),
                ConversationMessage(role="assistant", content=f"Resposta: {message}"),
            ],
        )
        raise RuntimeError(marker)

    monkeypatch.setattr(assistant, "process_message_result", persist_then_fail)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("Olá", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            assert first.status_code == 500
            assert first.headers["cache-control"] == "no-store"
            assert first.json() == {"code": "internal_error", "detail": "Erro interno."}
            assert marker not in first.text

            headers2 = await proof(client, key, raw, device, path="/chat")
            second = await post_chat(client, headers2, raw)
            assert second.status_code == 409
            assert second.headers["cache-control"] == "no-store"
            assert second.json() == {"code": "conflict", "detail": "Requisição em conflito."}
            assert calls == 1

            other_raw = body("outro", request_id=request_id)
            headers3 = await proof(client, key, other_raw, device, path="/chat")
            assert (await post_chat(client, headers3, other_raw)).status_code == 409
            assert calls == 1

            user_id = str(registry.owner_id)
            session = assistant.session_manager.get_or_create_main_session(user_id)
            history = assistant.session_manager.get_history(user_id, session.session_id)
            assert [(message.role, message.content) for message in history] == [
                ("user", "Olá"),
                ("assistant", "Resposta: Olá"),
            ]
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_excecao_sem_persistir_libera_reserva(tmp_path, monkeypatch):
    provider = CountingProvider()
    app, registry, assistant = make_env(tmp_path, provider=provider)
    calls = 0
    original = assistant.process_message_result

    def fail_once(*args, **kwargs):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("marcador-ficticio-A51-sem-persistir")
        return original(*args, **kwargs)

    monkeypatch.setattr(assistant, "process_message_result", fail_once)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("Olá", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            assert first.status_code == 500

            headers2 = await proof(client, key, raw, device, path="/chat")
            second = await post_chat(client, headers2, raw)
            assert second.status_code == 200
            assert second.json() == {"response": "Resposta: Olá"}
            assert calls == 2
            assert provider.calls == 1

            user_id = str(registry.owner_id)
            session = assistant.session_manager.get_or_create_main_session(user_id)
            history = assistant.session_manager.get_history(user_id, session.session_id)
            assert [(message.role, message.content) for message in history] == [
                ("user", "Olá"),
                ("assistant", "Resposta: Olá"),
            ]
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_timeout_recebe_502_em_cache_sem_historico_e_sem_unknown(tmp_path):
    entered = Event()
    release = Event()
    finished = Event()

    def handle(_message):
        entered.set()
        assert release.wait(TIMEOUT)
        finished.set()
        return "Resposta atrasada"

    provider = CountingProvider(handler=handle)
    app, registry, assistant = make_env(
        tmp_path,
        provider=provider,
        provider_timeout_seconds=0.05,
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("Olá", request_id=request_id)

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            assert first.status_code == 502
            assert first.headers["cache-control"] == "no-store"
            assert first.json() == {
                "code": "provider_unavailable",
                "detail": "Não foi possível obter resposta do provedor de IA.",
            }
            assert entered.is_set()
            assert provider.calls == 1

            headers2 = await proof(client, key, raw, device, path="/chat")
            second = await post_chat(client, headers2, raw)
            assert second.status_code == 502
            assert second.json() == first.json()
            assert provider.calls == 1

            user_id = str(registry.owner_id)
            session = assistant.session_manager.get_or_create_main_session(user_id)
            history = assistant.session_manager.get_history(user_id, session.session_id)
            assert history == []

            release.set()
            assert await asyncio.to_thread(finished.wait, TIMEOUT)
            history = assistant.session_manager.get_history(user_id, session.session_id)
            assert history == []
    finally:
        release.set()
        assistant.session_manager.close()
