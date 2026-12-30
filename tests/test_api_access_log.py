"""Testes de log estruturado de acesso da ponte HTTP (elion.api.access)."""

import asyncio
import json
import logging
from datetime import datetime
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.errors import ProviderConnectionError
from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.interfaces.api import auth_routes
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.server_lifecycle import AdmissionMiddleware, WorkTracker
from test_api_auth import generate_key
from test_api_auth_routes import enroll, proof
from test_api_chat import body, post_chat


EXPECTED_KEYS = {
    "timestamp",
    "method",
    "route",
    "status",
    "code",
    "latency_ms",
    "request_id",
    "outcome",
}
MARKER = "conteudo-sensivel-nao-logar"


class _FailingProvider(BaseAIProvider):
    provider_name = "failing"
    model_name = "failing-model"

    def __init__(self):
        self.calls = 0

    def generate_response(self, message: str) -> str:
        self.calls += 1
        raise ProviderConnectionError(MARKER)


def _make_env(tmp_path, *, provider=None):
    storage = AuthStorage(tmp_path / "auth.db")
    registry = PairingRegistry(storage, uuid4())
    manager = SessionManager(storage=SQLiteConversationStorage(tmp_path / "conversations.db"))
    assistant = ElionAssistant(
        provider=provider or MockAIProvider(),
        session_manager=manager,
    )
    app = create_app(assistant, registry)
    return app, registry, assistant


def _events(caplog):
    parsed = []
    for record in caplog.records:
        if record.name == "elion.api.access":
            event = json.loads(record.getMessage())
            assert set(event) == EXPECTED_KEYS
            assert isinstance(event["timestamp"], str)
            assert event["timestamp"].endswith("Z")
            datetime.fromisoformat(event["timestamp"].replace("Z", "+00:00"))
            assert isinstance(event["latency_ms"], (int, float))
            assert event["latency_ms"] >= 0
            parsed.append(event)
    return parsed


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_log_sucesso_health_e_chat_sem_vazar_dados_sensiveis(tmp_path, caplog):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body(MARKER, request_id=request_id)
            headers = await proof(client, key, raw, device, path="/chat")

            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                health = await client.get("/health")
                chat = await post_chat(client, headers, raw)

            assert health.status_code == 200
            assert chat.status_code == 200
            events = _events(caplog)
            assert len(events) == 2

            health_event, chat_event = events
            assert health_event["method"] == "GET"
            assert health_event["route"] == "/health"
            assert health_event["status"] == 200
            assert health_event["code"] is None
            assert health_event["request_id"] is None
            assert health_event["outcome"] == "success"

            assert chat_event["method"] == "POST"
            assert chat_event["route"] == "/chat"
            assert chat_event["status"] == 200
            assert chat_event["code"] is None
            assert chat_event["request_id"] == str(request_id)
            assert chat_event["outcome"] == "success"

            combined = "\n".join(record.getMessage() for record in caplog.records)
            for sensitive in (
                MARKER,
                device,
                str(registry.owner_id),
                headers["X-Elion-Challenge"],
                headers["X-Elion-Signature"],
            ):
                assert sensitive not in combined
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_401_unauthorized_sem_vazar_codigo_ou_assinatura(tmp_path, caplog):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            code = registry.issue().encode()
            wrong_code = b"AAAA-AAAA-AAAA-AAAA"
            pair_headers = await proof(client, key, wrong_code)

            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                pair_resp = await client.post("/auth/pair", headers=pair_headers, content=wrong_code)
                chat_resp = await client.post("/chat", content=body(MARKER))

            assert pair_resp.status_code == 401
            assert chat_resp.status_code == 401
            events = _events(caplog)
            assert len(events) == 2

            for event, expected_route in zip(events, ("/auth/pair", "/chat")):
                assert event["method"] == "POST"
                assert event["route"] == expected_route
                assert event["status"] == 401
                assert event["code"] == "unauthorized"
                assert event["request_id"] is None
                assert event["outcome"] == "error"

            combined = "\n".join(record.getMessage() for record in caplog.records)
            for sensitive in (
                MARKER,
                code.decode("utf-8"),
                wrong_code.decode("utf-8"),
                pair_headers["X-Elion-Signature"],
                pair_headers["X-Elion-Public-Key"],
                pair_headers["X-Elion-Challenge"],
            ):
                assert sensitive not in combined
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_replay_e_conflito_409(tmp_path, caplog):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw1 = body("primeira", request_id=request_id)
            raw2 = body("segunda", request_id=request_id)

            h1 = await proof(client, key, raw1, device, path="/chat")
            h2 = await proof(client, key, raw1, device, path="/chat")
            h3 = await proof(client, key, raw2, device, path="/chat")

            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                r1 = await post_chat(client, h1, raw1)
                r2 = await post_chat(client, h2, raw1)
                r3 = await post_chat(client, h3, raw2)

            assert r1.status_code == 200
            assert r2.status_code == 200
            assert r3.status_code == 409

            events = _events(caplog)
            assert len(events) == 3

            assert (events[0]["status"], events[0]["code"], events[0]["outcome"]) == (200, None, "success")
            assert (events[1]["status"], events[1]["code"], events[1]["outcome"]) == (200, None, "replay")
            assert (events[2]["status"], events[2]["code"], events[2]["outcome"]) == (409, "conflict", "conflict")
            assert all(event["request_id"] == str(request_id) for event in events)
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_429_rate_limited(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(auth_routes, "monotonic", lambda: 100.0)
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            await enroll(client, registry, key)
            for _ in range(5):
                assert (await client.post("/auth/pair", content=b"")).status_code == 400

            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                blocked = await client.post("/auth/pair", content=b"")

            assert blocked.status_code == 429
            events = _events(caplog)
            assert len(events) == 1
            assert events[0]["route"] == "/auth/pair"
            assert events[0]["status"] == 429
            assert events[0]["code"] == "rate_limited"
            assert events[0]["request_id"] is None
            assert events[0]["outcome"] == "error"
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_502_provider_unavailable_e_replay(tmp_path, caplog):
    provider = _FailingProvider()
    app, registry, assistant = _make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            request_id = uuid4()
            raw = body("Oi", request_id=request_id)
            h1 = await proof(client, key, raw, device, path="/chat")
            h2 = await proof(client, key, raw, device, path="/chat")

            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                first = await post_chat(client, h1, raw)
                replay = await post_chat(client, h2, raw)

            assert first.status_code == 502
            assert replay.status_code == 502
            assert provider.calls == 1

            events = _events(caplog)
            assert len(events) == 2
            assert (events[0]["status"], events[0]["code"], events[0]["outcome"]) == (
                502, "provider_unavailable", "error"
            )
            assert (events[1]["status"], events[1]["code"], events[1]["outcome"]) == (
                502, "provider_unavailable", "replay"
            )
            assert all(event["request_id"] == str(request_id) for event in events)
            assert MARKER not in "\n".join(record.getMessage() for record in caplog.records)
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_rota_desconhecida_nao_vaza_path_nem_query(tmp_path, caplog):
    app, _, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                response = await client.get(f"/{MARKER}?token={MARKER}")

            assert response.status_code == 404
            events = _events(caplog)
            assert len(events) == 1
            assert events[0]["method"] == "GET"
            assert events[0]["route"] == "other"
            assert events[0]["status"] == 404
            assert events[0]["code"] == "not_found"
            assert events[0]["outcome"] == "error"
            assert MARKER not in caplog.records[0].getMessage()
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_admission_middleware_503(tmp_path, caplog):
    app, _, assistant = _make_env(tmp_path)
    tracker = WorkTracker()
    tracker.accepting = False
    app.add_middleware(AdmissionMiddleware, tracker=tracker)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                response = await client.post("/chat", content=body("Oi"))

            assert response.status_code == 503
            events = _events(caplog)
            assert len(events) == 1
            assert events[0]["method"] == "POST"
            assert events[0]["route"] == "/chat"
            assert events[0]["status"] == 503
            assert events[0]["code"] == "service_unavailable"
            assert events[0]["request_id"] is None
            assert events[0]["outcome"] == "error"
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_log_cancelamento_registra_status_none(tmp_path, caplog):
    app, _, assistant = _make_env(tmp_path)
    reading = asyncio.Event()

    async def stream():
        reading.set()
        await asyncio.Event().wait()
        yield b""

    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            with caplog.at_level(logging.INFO, logger="elion.api.access"):
                task = asyncio.create_task(client.post("/auth/check", content=stream()))
                await asyncio.wait_for(reading.wait(), timeout=5)
                task.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await task

            events = _events(caplog)
            assert len(events) == 1
            assert events[0]["method"] == "POST"
            assert events[0]["route"] == "/auth/check"
            assert events[0]["status"] is None
            assert events[0]["code"] is None
            assert events[0]["request_id"] is None
            assert events[0]["outcome"] == "error"
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_falha_no_logger_nao_derruba_requisicao(tmp_path, monkeypatch):
    app, registry, assistant = _make_env(tmp_path)

    def explode(*args, **kwargs):
        raise RuntimeError("falha simulada no logger")

    monkeypatch.setattr(logging.getLogger("elion.api.access"), "info", explode)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.get("/health")).status_code == 200
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("Olá")
            headers = await proof(client, key, raw, device, path="/chat")
            assert (await post_chat(client, headers, raw)).status_code == 200
    finally:
        assistant.session_manager.close()
