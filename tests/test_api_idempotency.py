"""Testes de idempotência do POST /chat (A.5.1)."""

import asyncio
from threading import Event
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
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


def make_env(tmp_path, provider=None, clock=None):
    storage = AuthStorage(tmp_path / "auth.db", clock=clock or FakeClock())
    registry = PairingRegistry(storage, uuid4())
    manager = SessionManager(storage=SQLiteConversationStorage(tmp_path / "conversations.db"))
    assistant = ElionAssistant(provider=provider or MockAIProvider(), session_manager=manager)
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
async def test_reenvio_com_mesma_chave_e_corpo_devolve_cache_sem_rechamar_provedor(tmp_path):
    provider = CountingProvider()
    app, registry, assistant = make_env(tmp_path, provider=provider)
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
                "detail": "Não foi possível obter resposta do provedor de IA."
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
async def test_chave_expirada_e_reserva_orfa_sao_limpas_pelo_clock(tmp_path):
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
            "reserved",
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
