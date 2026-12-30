"""Testes do contrato de erros HTTP da ponte elion-v1 (sem espelhar implementação)."""

import asyncio
import sqlite3
from threading import Event
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.errors import ProviderConnectionError
from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.interfaces.api import app as app_module
from elion.interfaces.api import auth_routes
from elion.interfaces.api import chat as chat_routes
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import (
    AuthStorage,
    IDEMPOTENCY_IN_PROGRESS_TTL,
    IDEMPOTENCY_TTL,
)
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.server_lifecycle import AdmissionMiddleware, WorkTracker
from test_api_auth import generate_key, public_bytes
from test_api_auth_routes import enroll, proof
from test_api_chat import body, post_chat


MARKER = "marcador-contrato-erro-v1"
WAIT_TIMEOUT = 5


class _FakeClock:
    def __init__(self, now: float = 1000.0):
        self.now = now

    def __call__(self) -> float:
        return self.now


class _ControlledProvider(BaseAIProvider):
    provider_name = "controlled"
    model_name = "controlled-model"

    def __init__(self, handler=None):
        self.calls = 0
        self._handler = handler

    def generate_response(self, message: str) -> str:
        self.calls += 1
        if self._handler is not None:
            return self._handler(message)
        return f"Resposta controlada: {message}"


def assert_error_contract(
    response,
    *,
    expected_status: int,
    expected_code: str,
    expected_detail: str,
    marker: str | None = None,
):
    assert response.status_code == expected_status
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-type"].startswith("application/json")
    payload = response.json()
    assert isinstance(payload, dict)
    assert set(payload) == {"code", "detail"}
    assert payload["code"] == expected_code
    assert payload["detail"] == expected_detail
    if marker is not None:
        assert marker not in response.text
        assert marker not in repr(response.headers)
    return payload


def _make_env(tmp_path, *, provider=None, clock=None, provider_timeout_seconds=None):
    storage = AuthStorage(tmp_path / "auth.db", clock=clock or _FakeClock())
    registry = PairingRegistry(storage, uuid4())
    manager = SessionManager(storage=SQLiteConversationStorage(tmp_path / "conversations.db"))
    assistant = ElionAssistant(
        provider=provider or MockAIProvider(),
        session_manager=manager,
        provider_timeout_seconds=provider_timeout_seconds,
    )
    app = create_app(assistant, registry)
    return app, registry, assistant


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.anyio
async def test_contrato_400_invalid_request(tmp_path):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            empty_chat = body("", request_id=uuid4())
            chat_headers = await proof(client, key, empty_chat, device, path="/chat")

            responses = [
                await client.post("/auth/challenge", content=b"{"),
                await client.post(
                    "/auth/challenge",
                    json={
                        "purpose": "pair",
                        "public_key": public_bytes(generate_key()).hex(),
                        "extra": MARKER,
                    },
                ),
                await client.post("/auth/pair", content=b"AAAA-AAAA-AAAA-AAAA"),
                await client.post("/auth/pair", content=b"{"),
                await client.post("/auth/check", json={"x": 1}),
                await client.post("/auth/check", content=b""),
                await post_chat(client, chat_headers, empty_chat),
                await client.post("/chat?a=1", headers=chat_headers, content=empty_chat),
            ]
            for response in responses:
                assert_error_contract(
                    response,
                    expected_status=400,
                    expected_code="invalid_request",
                    expected_detail="Requisição inválida.",
                    marker=MARKER,
                )
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_401_unauthorized_uniforme(tmp_path):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            registry.issue()

            wrong_code = b"AAAA-AAAA-AAAA-AAAA"
            pair_headers = await proof(client, key, wrong_code)
            bad_check_headers = await proof(client, generate_key(), b"", device)

            raw_chat = body("Olá")
            malformed_chat_headers = await proof(client, key, raw_chat, device, path="/chat")
            malformed_chat_headers["X-Elion-Challenge"] = "zz"
            revoked_chat_headers = await proof(client, key, raw_chat, device, path="/chat")
            assert registry.revoke(UUID(device))

            responses = [
                await client.post(
                    "/auth/challenge",
                    json={"purpose": "authenticate", "device_id": str(uuid4())},
                ),
                await client.post(
                    "/auth/challenge",
                    json={"purpose": "authenticate", "device_id": device},
                ),
                await client.post("/auth/pair", headers=pair_headers, content=wrong_code),
                await client.post("/auth/check", headers=bad_check_headers, content=b""),
                await client.post("/chat", content=raw_chat),
                await client.post("/chat", headers=malformed_chat_headers, content=raw_chat),
                await post_chat(client, revoked_chat_headers, raw_chat),
            ]
            payloads = [
                assert_error_contract(
                    response,
                    expected_status=401,
                    expected_code="unauthorized",
                    expected_detail="Autenticação recusada.",
                )
                for response in responses
            ]
            assert all(payload == payloads[0] for payload in payloads)
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_404_not_found_em_ambos_os_caminhos():
    app = create_app(Mock())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for path in ("/nao-existe", "/auth/inexistente"):
            response = await client.get(path)
            assert_error_contract(
                response,
                expected_status=404,
                expected_code="not_found",
                expected_detail="Rota inexistente.",
            )


@pytest.mark.anyio
async def test_contrato_405_method_not_allowed_em_ambos_os_caminhos():
    app = create_app(Mock())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        responses = [
            await client.post("/health"),
            await client.get("/chat"),
            await client.get("/auth/challenge"),
        ]
        for response in responses:
            assert_error_contract(
                response,
                expected_status=405,
                expected_code="method_not_allowed",
                expected_detail="Método inválido.",
            )


@pytest.mark.anyio
async def test_contrato_409_conflict_corpo_diferente_e_em_andamento(tmp_path):
    entered = Event()
    release = Event()

    def slow_handler(message: str) -> str:
        if message == "demorada":
            entered.set()
            assert release.wait(WAIT_TIMEOUT)
        return f"Resposta: {message}"

    provider = _ControlledProvider(handler=slow_handler)
    app, registry, assistant = _make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)

            # 1) Mesmo request_id com corpo diferente.
            req_diff = uuid4()
            raw1 = body("primeira", request_id=req_diff)
            raw2 = body(MARKER, request_id=req_diff)
            headers1 = await proof(client, key, raw1, device, path="/chat")
            assert (await post_chat(client, headers1, raw1)).status_code == 200
            headers2 = await proof(client, key, raw2, device, path="/chat")
            conflict_diff = await post_chat(client, headers2, raw2)
            assert_error_contract(
                conflict_diff,
                expected_status=409,
                expected_code="conflict",
                expected_detail="Requisição em conflito.",
                marker=MARKER,
            )

            # 2) Requisição concorrente enquanto a primeira ainda está in_progress.
            req_slow = uuid4()
            slow_raw = body("demorada", request_id=req_slow)
            slow_h1 = await proof(client, key, slow_raw, device, path="/chat")
            slow_h2 = await proof(client, key, slow_raw, device, path="/chat")
            first_task = asyncio.create_task(post_chat(client, slow_h1, slow_raw))
            assert await asyncio.to_thread(entered.wait, WAIT_TIMEOUT)
            conflict_in_progress = await asyncio.wait_for(
                post_chat(client, slow_h2, slow_raw), WAIT_TIMEOUT
            )
            assert_error_contract(
                conflict_in_progress,
                expected_status=409,
                expected_code="conflict",
                expected_detail="Requisição em conflito.",
            )
            release.set()
            assert (await asyncio.wait_for(first_task, WAIT_TIMEOUT)).status_code == 200
    finally:
        release.set()
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_409_conflict_estado_unknown_apos_reinicio(tmp_path, monkeypatch):
    auth_path = tmp_path / "auth.db"
    conversations_path = tmp_path / "conversations.db"
    clock = _FakeClock(1000.0)
    owner = uuid4()
    provider = _ControlledProvider()
    request_id = uuid4()
    raw = body("Olá", request_id=request_id)

    storage1 = AuthStorage(auth_path, clock=clock)
    registry1 = PairingRegistry(storage1, owner)
    manager1 = SessionManager(storage=SQLiteConversationStorage(conversations_path))
    assistant1 = ElionAssistant(provider=provider, session_manager=manager1)
    app1 = create_app(assistant1, registry1)
    try:
        async with AsyncClient(transport=ASGITransport(app=app1), base_url="http://test") as client1:
            key = generate_key()
            device = await enroll(client1, registry1, key)
            headers = await proof(client1, key, raw, device, path="/chat")

            def crash_finish(*args, **kwargs):
                raise RuntimeError(MARKER)

            monkeypatch.setattr(storage1, "finish_chat", crash_finish)
            crashed = await post_chat(client1, headers, raw)
            assert_error_contract(
                crashed,
                expected_status=500,
                expected_code="internal_error",
                expected_detail="Erro interno.",
                marker=MARKER,
            )
    finally:
        manager1.close()

    clock.now += IDEMPOTENCY_TTL + IDEMPOTENCY_IN_PROGRESS_TTL + 1
    storage2 = AuthStorage(auth_path, clock=clock)
    registry2 = PairingRegistry(storage2, owner)
    manager2 = SessionManager(storage=SQLiteConversationStorage(conversations_path))
    assistant2 = ElionAssistant(provider=provider, session_manager=manager2)
    app2 = create_app(assistant2, registry2)
    try:
        async with AsyncClient(transport=ASGITransport(app=app2), base_url="http://test") as client2:
            headers_resend = await proof(client2, key, raw, device, path="/chat")
            unknown = await post_chat(client2, headers_resend, raw)
            assert_error_contract(
                unknown,
                expected_status=409,
                expected_code="conflict",
                expected_detail="Requisição em conflito.",
            )
            assert provider.calls == 1
    finally:
        manager2.close()


@pytest.mark.anyio
@pytest.mark.parametrize("path", ["/auth/challenge", "/auth/pair", "/auth/check", "/chat"])
async def test_contrato_413_payload_too_large(path):
    app = create_app(Mock())
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(path, content=b"x" * 8193)
        assert_error_contract(
            response,
            expected_status=413,
            expected_code="payload_too_large",
            expected_detail="Corpo muito grande.",
        )


@pytest.mark.anyio
async def test_contrato_422_validation_error_sem_eco():
    app = create_app(Mock())

    @app.get("/_test/validation")
    async def validation_probe(x: int):
        return {"x": x}

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/_test/validation", params={"x": MARKER})
        assert_error_contract(
            response,
            expected_status=422,
            expected_code="invalid_request",
            expected_detail="Requisição inválida.",
            marker=MARKER,
        )


@pytest.mark.anyio
async def test_contrato_429_rate_limited(tmp_path, monkeypatch):
    monkeypatch.setattr(auth_routes, "monotonic", lambda: 100.0)
    monkeypatch.setattr(chat_routes, "monotonic", lambda: 100.0)
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            for path in ("/auth/pair", "/auth/check"):
                for _ in range(5):
                    assert (await client.post(path, content=b"")).status_code == 400
                blocked = await client.post(path, content=b"")
                assert_error_contract(
                    blocked,
                    expected_status=429,
                    expected_code="rate_limited",
                    expected_detail="Limite de tentativas atingido.",
                )

            for _ in range(20):
                raw = body("Oi")
                headers = await proof(client, key, raw, device, path="/chat")
                assert (await post_chat(client, headers, raw)).status_code == 200
            raw = body("Oi")
            headers = await proof(client, key, raw, device, path="/chat")
            blocked_chat = await post_chat(client, headers, raw)
            assert_error_contract(
                blocked_chat,
                expected_status=429,
                expected_code="rate_limited",
                expected_detail="Limite de tentativas atingido.",
            )
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_500_internal_error_sem_eco(tmp_path, monkeypatch):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("Oi")
            headers = await proof(client, key, raw, device, path="/chat")

            def fail_chat(*args, **kwargs):
                raise RuntimeError(MARKER)

            monkeypatch.setattr(assistant, "process_message_result", fail_chat)
            chat_error = await post_chat(client, headers, raw)
            assert_error_contract(
                chat_error,
                expected_status=500,
                expected_code="internal_error",
                expected_detail="Erro interno.",
                marker=MARKER,
            )

            def fail_health():
                raise RuntimeError(MARKER)

            monkeypatch.setattr(app_module, "HealthResponse", fail_health)
            health_error = await client.get("/health")
            assert_error_contract(
                health_error,
                expected_status=500,
                expected_code="internal_error",
                expected_detail="Erro interno.",
                marker=MARKER,
            )
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_502_provider_unavailable_e_replay(tmp_path):
    def fail_connection(_message: str) -> str:
        raise ProviderConnectionError(MARKER)

    provider = _ControlledProvider(handler=fail_connection)
    app, registry, assistant = _make_env(tmp_path, provider=provider)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("Oi", request_id=uuid4())

            headers1 = await proof(client, key, raw, device, path="/chat")
            first = await post_chat(client, headers1, raw)
            headers2 = await proof(client, key, raw, device, path="/chat")
            replay = await post_chat(client, headers2, raw)

            for response in (first, replay):
                assert_error_contract(
                    response,
                    expected_status=502,
                    expected_code="provider_unavailable",
                    expected_detail="Não foi possível obter resposta do provedor de IA.",
                    marker=MARKER,
                )
            assert provider.calls == 1
    finally:
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_502_timeout_do_provedor(tmp_path):
    entered = Event()
    release = Event()
    finished = Event()

    def block_provider(_message: str) -> str:
        entered.set()
        assert release.wait(WAIT_TIMEOUT)
        finished.set()
        return "Atrasada"

    provider = _ControlledProvider(handler=block_provider)
    app, registry, assistant = _make_env(
        tmp_path,
        provider=provider,
        provider_timeout_seconds=0.05,
    )
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            key = generate_key()
            device = await enroll(client, registry, key)
            raw = body("Oi", request_id=uuid4())
            headers = await proof(client, key, raw, device, path="/chat")

            timed_out = await post_chat(client, headers, raw)
            assert entered.is_set()
            assert_error_contract(
                timed_out,
                expected_status=502,
                expected_code="provider_unavailable",
                expected_detail="Não foi possível obter resposta do provedor de IA.",
            )
            release.set()
            assert await asyncio.to_thread(finished.wait, WAIT_TIMEOUT)
    finally:
        release.set()
        assistant.session_manager.close()


@pytest.mark.anyio
async def test_contrato_503_service_unavailable_unificado(tmp_path, monkeypatch):
    # Caminho 1: registry ausente.
    app_no_registry = create_app(Mock(), None)
    async with AsyncClient(
        transport=ASGITransport(app=app_no_registry), base_url="http://test"
    ) as client_no_registry:
        no_reg_chat = await client_no_registry.post("/chat", content=body("Oi"))
        no_reg_check = await client_no_registry.post("/auth/check", content=b"")

    # Caminho 2: erro operacional de SQLite em /chat.
    app_db, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(
            transport=ASGITransport(app=app_db), base_url="http://test"
        ) as client_db:
            key = generate_key()
            device = await enroll(client_db, registry, key)
            raw = body("Oi")
            headers = await proof(client_db, key, raw, device, path="/chat")

            def fail_sqlite(*args, **kwargs):
                raise sqlite3.OperationalError(MARKER)

            monkeypatch.setattr(assistant, "process_message_result", fail_sqlite)
            sqlite_error = await post_chat(client_db, headers, raw)
    finally:
        assistant.session_manager.close()

    # Caminho 3: AdmissionMiddleware fora de admissão (--joint).
    tracker = WorkTracker()
    tracker.accepting = False
    app_admission = create_app(Mock(), None)
    app_admission.add_middleware(AdmissionMiddleware, tracker=tracker)
    async with AsyncClient(
        transport=ASGITransport(app=app_admission), base_url="http://test"
    ) as client_admission:
        adm_health = await client_admission.get("/health")
        adm_chat = await client_admission.post("/chat", content=body("Oi"))

    payloads = [
        assert_error_contract(
            response,
            expected_status=503,
            expected_code="service_unavailable",
            expected_detail="Serviço indisponível.",
            marker=MARKER,
        )
        for response in (no_reg_chat, no_reg_check, sqlite_error, adm_health, adm_chat)
    ]
    assert all(payload == payloads[0] for payload in payloads)


@pytest.mark.anyio
async def test_contrato_fallback_request_rejected_sem_eco():
    app = create_app(Mock())

    @app.get("/_test/teapot")
    async def teapot():
        raise HTTPException(418, detail=MARKER, headers={"X-Leak": MARKER})

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.get("/_test/teapot")
        assert_error_contract(
            response,
            expected_status=418,
            expected_code="request_rejected",
            expected_detail="Requisição recusada.",
            marker=MARKER,
        )


@pytest.mark.anyio
async def test_controle_respostas_de_sucesso_compativeis_com_android(tmp_path):
    app, registry, assistant = _make_env(tmp_path)
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            health = await client.get("/health")
            assert health.status_code == 200
            assert health.text == '{"status":"ok"}'
            assert "cache-control" not in health.headers

            key = generate_key()
            public_hex = public_bytes(key).hex()
            challenge_resp = await client.post(
                "/auth/challenge",
                json={"purpose": "pair", "public_key": public_hex},
            )
            assert challenge_resp.status_code == 200
            assert challenge_resp.headers["cache-control"] == "no-store"
            challenge_json = challenge_resp.json()
            assert set(challenge_json) == {"device_id", "challenge", "expires_in"}
            assert challenge_json["expires_in"] == 60

            code_body = registry.issue().encode()
            pair_headers = await proof(client, key, code_body)
            pair_resp = await client.post("/auth/pair", headers=pair_headers, content=code_body)
            assert pair_resp.status_code == 201
            assert pair_resp.headers["cache-control"] == "no-store"
            pair_json = pair_resp.json()
            assert set(pair_json) == {"paired", "device_id"}
            assert pair_json["paired"] is True
            device = pair_json["device_id"]

            for check_body in (b"", b"{}"):
                check_headers = await proof(client, key, check_body, device)
                check_resp = await client.post(
                    "/auth/check", headers=check_headers, content=check_body
                )
                assert check_resp.status_code == 200
                assert check_resp.headers["cache-control"] == "no-store"
                assert check_resp.text == '{"authenticated":true}'

            raw_chat = body("Olá")
            chat_headers = await proof(client, key, raw_chat, device, path="/chat")
            chat_resp = await post_chat(client, chat_headers, raw_chat)
            assert chat_resp.status_code == 200
            assert chat_resp.headers["cache-control"] == "no-store"
            assert set(chat_resp.json()) == {"response"}
    finally:
        assistant.session_manager.close()
