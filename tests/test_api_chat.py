import asyncio
import json
import logging
import sqlite3
from threading import Event, Lock
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from elion.core.assistant import ElionAssistant
from elion.core.conversation.manager import SessionManager
from elion.core.conversation.models import ConversationMessage
from elion.core.conversation.sqlite_storage import SQLiteConversationStorage
from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from elion.core.execution.metadata import AssistantResult, ExecutionMetadata
from elion.core.providers.base import BaseAIProvider
from elion.core.providers.mock import MockAIProvider
from elion.interfaces.api import chat as chat_routes
from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import AuthStorage, Challenge
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.server_lifecycle import AdmissionMiddleware, WorkTracker
from test_api_auth import generate_key, pair_device, sign
from test_api_auth_routes import enroll, proof


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def registry(tmp_path):
    return PairingRegistry(AuthStorage(tmp_path / "auth.db"), uuid4())


def make_assistant(provider=None, path=":memory:"):
    manager = SessionManager(storage=SQLiteConversationStorage(path))
    return ElionAssistant(provider=provider or MockAIProvider(), session_manager=manager)


@pytest.fixture
def assistant(tmp_path):
    assistant = make_assistant(path=tmp_path / "conversations.db")
    yield assistant
    assistant.session_manager.close()


@pytest.fixture
async def client(registry, assistant):
    app = create_app(assistant, registry)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


def body(message, request_id=None):
    return json.dumps(
        {"request_id": str(request_id or uuid4()), "message": message},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def spy_assistant(monkeypatch, assistant):
    spy = Mock(wraps=assistant.process_message_result)
    monkeypatch.setattr(assistant, "process_message_result", spy)
    return spy


async def post_chat(client, headers, raw):
    return await client.post("/chat", headers=headers, content=raw)


class CountingProvider(BaseAIProvider):
    provider_name = "counting"
    model_name = "counting-model"

    def __init__(self, fail=False):
        self.calls = 0
        self.fail = fail

    def generate_response(self, message: str) -> str:
        self.calls += 1
        if self.fail:
            raise ProviderConnectionError("marcador-ficticio-A42")
        return f"Resposta única: {message}"


@pytest.mark.anyio
async def test_chat_autenticado_usa_mock_uma_vez_e_sessao_principal(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Olá")
    headers = await proof(client, key, raw, device, path="/chat")
    spy = spy_assistant(monkeypatch, assistant)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 200
    assert result.headers["cache-control"] == "no-store"
    assert set(result.json()) == {"response"}
    assert result.json() == {"response": "Resposta simulada: Olá"}
    spy.assert_called_once_with(
        "Olá", user_id=str(registry.owner_id), owner_id=registry.owner_id
    )
    user_id = str(registry.owner_id)
    session = assistant.session_manager.get_or_create_main_session(user_id)
    history = assistant.session_manager.get_history(user_id, session.session_id)
    assert [(message.role, message.content) for message in history] == [
        ("user", "Olá"),
        ("assistant", "Resposta simulada: Olá"),
    ]


@pytest.mark.anyio
async def test_desafio_novo_por_mensagem_e_replay_recusado(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")

    assert (await post_chat(client, headers, raw)).status_code == 200
    replay = await post_chat(client, headers, raw)
    assert replay.status_code == 401
    assert replay.headers["cache-control"] == "no-store"

    fresh = await proof(client, key, raw, device, path="/chat")
    assert fresh["X-Elion-Challenge"] != headers["X-Elion-Challenge"]
    assert (await post_chat(client, fresh, raw)).status_code == 200


@pytest.mark.anyio
async def test_desafio_consumido_em_check_nao_serve_para_chat(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    device = await enroll(client, registry, key)
    check_body = b"{}"
    headers = await proof(client, key, check_body, device)
    assert (await client.post("/auth/check", headers=headers, content=check_body)).status_code == 200

    raw = body("Oi")
    challenge = Challenge(UUID(device), bytes.fromhex(headers["X-Elion-Challenge"]))
    chat_headers = dict(headers)
    chat_headers["X-Elion-Signature"] = sign(
        key, challenge, "authenticate", "POST", "/chat", raw
    ).hex()
    spy = spy_assistant(monkeypatch, assistant)

    result = await post_chat(client, chat_headers, raw)

    assert result.status_code == 401
    spy.assert_not_called()


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["path", "body", "method"])
async def test_assinatura_sobre_requisicao_efetiva(
    client, registry, assistant, monkeypatch, case
):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Oi")
    if case == "path":
        headers = await proof(client, key, raw, device, path="/auth/check")
    elif case == "body":
        headers = await proof(client, key, body("Outro"), device, path="/chat")
    else:
        headers = await proof(client, key, raw, device, method="GET", path="/chat")
    spy = spy_assistant(monkeypatch, assistant)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 401
    assert result.headers["cache-control"] == "no-store"
    spy.assert_not_called()


@pytest.mark.anyio
async def test_identidade_do_servidor_ignora_cabecalho(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")
    headers["X-Owner-Id"] = str(uuid4())
    spy = spy_assistant(monkeypatch, assistant)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 200
    spy.assert_called_once_with(
        "Oi", user_id=str(registry.owner_id), owner_id=registry.owner_id
    )


@pytest.mark.anyio
async def test_aparelho_de_outro_proprietario_recusado(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    other = PairingRegistry(registry.storage, uuid4())
    device = pair_device(other, other.issue(), key)
    challenge = registry.storage.authentication_challenge(device.device_id)
    raw = body("Oi")
    headers = {
        "X-Elion-Device-Id": str(device.device_id),
        "X-Elion-Challenge": challenge.nonce.hex(),
        "X-Elion-Signature": sign(
            key, challenge, "authenticate", "POST", "/chat", raw
        ).hex(),
    }
    spy = spy_assistant(monkeypatch, assistant)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 401
    spy.assert_not_called()
    denied = await client.post(
        "/auth/challenge",
        json={"purpose": "authenticate", "device_id": str(device.device_id)},
    )
    assert denied.status_code == 401


@pytest.mark.anyio
async def test_sessao_principal_do_dono_reutilizada(client, registry, assistant):
    key = generate_key()
    device = await enroll(client, registry, key)
    user_id = str(registry.owner_id)
    session = assistant.session_manager.get_or_create_main_session(user_id)
    assistant.session_manager.add_message(
        user_id,
        session.session_id,
        ConversationMessage(role="user", content="anterior"),
    )
    raw = body("Olá")
    headers = await proof(client, key, raw, device, path="/chat")

    result = await post_chat(client, headers, raw)

    assert result.status_code == 200
    same = assistant.session_manager.get_or_create_main_session(user_id)
    assert same.session_id == session.session_id
    history = assistant.session_manager.get_history(user_id, session.session_id)
    assert [message.content for message in history] == [
        "anterior",
        "Olá",
        "Resposta simulada: Olá",
    ]


@pytest.mark.anyio
@pytest.mark.parametrize("raw", [
    b'{"message":""}',
    json.dumps({"message": "   \n\t"}, separators=(",", ":")).encode(),
    json.dumps({"message": "x" * 4001}, separators=(",", ":")).encode(),
    b'{"message":123}',
    b'{"message":true}',
    json.dumps({"message": "Oi", "session_id": "outro"}, separators=(",", ":")).encode(),
    json.dumps({"message": "Oi", "owner_id": "marcador-ficticio-A42"}, separators=(",", ":")).encode(),
    b'{"message":"marcador-ficticio-A42"',
])
async def test_mensagem_invalida_recusada(
    client, registry, assistant, monkeypatch, raw
):
    key = generate_key()
    device = await enroll(client, registry, key)
    headers = await proof(client, key, raw, device, path="/chat")
    spy = spy_assistant(monkeypatch, assistant)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 400
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"code": "invalid_request", "detail": "Requisição inválida."}
    assert "marcador-ficticio-A42" not in result.text
    spy.assert_not_called()


@pytest.mark.anyio
async def test_mensagem_de_4000_caracteres_aceita(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    message = "a" * 4000
    raw = body(message)
    assert len(raw) <= 8192
    headers = await proof(client, key, raw, device, path="/chat")

    result = await post_chat(client, headers, raw)

    assert result.status_code == 200
    assert result.json() == {"response": "Resposta simulada: " + message}


@pytest.mark.anyio
async def test_corpo_multibyte_maior_que_8k_recusado(client):
    raw = body("\U0001F600" * 2100)
    assert len("\U0001F600" * 2100) <= 4000
    assert len(raw) > 8192

    result = await client.post("/chat", content=raw)

    assert result.status_code == 413
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"code": "payload_too_large", "detail": "Corpo muito grande."}


@pytest.mark.anyio
@pytest.mark.parametrize("chunked", [False, True])
async def test_corpo_acima_de_8192_recusado(
    client, assistant, monkeypatch, chunked
):
    spy = spy_assistant(monkeypatch, assistant)
    if chunked:
        async def chunks():
            yield b"x" * 8192
            yield b"y"

        result = await client.post("/chat", content=chunks())
    else:
        result = await client.post("/chat", content=b"x" * 8193)

    assert result.status_code == 413
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"code": "payload_too_large", "detail": "Corpo muito grande."}
    spy.assert_not_called()


@pytest.mark.anyio
async def test_limite_exato_de_8192_passa_para_validacao(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = b" " * 8192
    headers = await proof(client, key, raw, device, path="/chat")

    result = await post_chat(client, headers, raw)

    assert result.status_code == 400
    assert result.json() == {"code": "invalid_request", "detail": "Requisição inválida."}


@pytest.mark.anyio
async def test_prova_ausente_duplicada_ou_malformada(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")
    spy = spy_assistant(monkeypatch, assistant)

    missing = await client.post("/chat", content=raw)
    assert missing.status_code == 401
    duplicate = await client.post(
        "/chat",
        headers=[
            ("X-Elion-Device-Id", headers["X-Elion-Device-Id"]),
            ("X-Elion-Challenge", headers["X-Elion-Challenge"]),
            ("X-Elion-Signature", headers["X-Elion-Signature"]),
            ("X-Elion-Signature", headers["X-Elion-Signature"]),
        ],
        content=raw,
    )
    assert duplicate.status_code == 401
    malformed = dict(headers)
    malformed["X-Elion-Challenge"] = "zz"
    bad = await client.post("/chat", headers=malformed, content=raw)
    assert bad.status_code == 401
    for response in (missing, duplicate, bad):
        assert response.status_code == 401
        assert response.headers["cache-control"] == "no-store"
        assert response.json() == {"code": "unauthorized", "detail": "Autenticação recusada."}
    spy.assert_not_called()


@pytest.mark.anyio
async def test_aparelho_desconhecido_ou_revogado_recusado(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Oi")
    revoked_headers = await proof(client, key, raw, device, path="/chat")
    assert registry.revoke(UUID(device))
    spy = spy_assistant(monkeypatch, assistant)

    revoked = await post_chat(client, revoked_headers, raw)
    assert revoked.status_code == 401

    challenge = Challenge(uuid4(), b"\x01" * 32)
    unknown_headers = {
        "X-Elion-Device-Id": str(challenge.device_id),
        "X-Elion-Challenge": challenge.nonce.hex(),
        "X-Elion-Signature": sign(
            key, challenge, "authenticate", "POST", "/chat", raw
        ).hex(),
    }
    unknown = await post_chat(client, unknown_headers, raw)
    assert unknown.status_code == 401
    assert revoked.json() == unknown.json() == {"code": "unauthorized", "detail": "Autenticação recusada."}
    spy.assert_not_called()


@pytest.mark.anyio
@pytest.mark.parametrize("failure, status, code, detail", [
    (sqlite3.OperationalError, 503, "service_unavailable", "Serviço indisponível."),
    (ValueError, 500, "internal_error", "Erro interno."),
    (RuntimeError, 500, "internal_error", "Erro interno."),
])
async def test_falha_interna_sanitizada_e_sem_reenvio(
    client, registry, assistant, monkeypatch, caplog, capsys,
    failure, status, code, detail,
):
    marker = "marcador-ficticio-A42"
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body(marker)
    headers = await proof(client, key, raw, device, path="/chat")
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise failure(marker)

    monkeypatch.setattr(assistant, "process_message_result", fail)
    caplog.set_level(logging.DEBUG)

    result = await post_chat(client, headers, raw)

    assert result.status_code == status
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"code": code, "detail": detail}
    assert calls == 1
    assert marker not in result.text + caplog.text + str(capsys.readouterr())
    replay = await post_chat(client, headers, raw)
    assert replay.status_code == 401
    assert calls == 1


@pytest.mark.anyio
@pytest.mark.parametrize("fail, status, expected", [
    (False, 200, {"response": "Resposta única: Olá"}),
    (
        True,
        502,
        {
            "code": "provider_unavailable",
            "detail": "Não foi possível obter resposta do provedor de IA.",
        },
    ),
])
async def test_provedor_chamado_uma_vez_sem_reenvio(
    client, registry, assistant, fail, status, expected
):
    provider = CountingProvider(fail=fail)
    assistant.provider = provider
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Olá")
    headers = await proof(client, key, raw, device, path="/chat")

    result = await post_chat(client, headers, raw)

    assert result.status_code == status
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == expected
    assert "marcador-ficticio-A42" not in result.text
    assert provider.calls == 1


@pytest.mark.anyio
@pytest.mark.parametrize("error_type", [
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderError,
])
async def test_falha_de_provedor_recebe_502_generico_sem_eco(
    client, registry, assistant, monkeypatch, caplog, capsys, error_type
):
    marker = "marcador-ficticio-A43"
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise error_type(marker)

    monkeypatch.setattr(assistant.provider, "generate_conversation_result", fail)
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Olá")
    headers = await proof(client, key, raw, device, path="/chat")
    caplog.set_level(logging.DEBUG)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 502
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {
        "code": "provider_unavailable",
        "detail": "Não foi possível obter resposta do provedor de IA.",
    }
    assert calls == 1
    assert marker not in result.text + repr(result.headers) + caplog.text + str(capsys.readouterr())
    user_id = str(registry.owner_id)
    session = assistant.session_manager.get_or_create_main_session(user_id)
    assert assistant.session_manager.get_history(user_id, session.session_id) == []

    replay = await post_chat(client, headers, raw)
    assert replay.status_code == 401
    assert calls == 1


@pytest.mark.anyio
async def test_ausencia_de_modelo_recebe_502_generico(
    client, registry, assistant, monkeypatch
):
    marker = "marcador-ficticio-A43"

    class EmptyRouter:
        def select_candidates_for_task_adaptive(self, profile):
            raise LookupError(marker)

    assistant.provider = None
    assistant.model_router = EmptyRouter()
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Olá")
    headers = await proof(client, key, raw, device, path="/chat")

    result = await post_chat(client, headers, raw)

    assert result.status_code == 502
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {
        "code": "provider_unavailable",
        "detail": "Não foi possível obter resposta do provedor de IA.",
    }
    assert marker not in result.text
    assert "modelo" not in result.text


@pytest.mark.anyio
async def test_sem_provider_nem_roteador_recebe_502_generico_sem_eco(
    client, registry, assistant, monkeypatch, caplog, capsys
):
    marker = "marcador-ficticio-A43"
    assistant.provider = None
    assistant.model_router = None
    spy = spy_assistant(monkeypatch, assistant)
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body(marker)
    headers = await proof(client, key, raw, device, path="/chat")
    caplog.set_level(logging.DEBUG)

    result = await post_chat(client, headers, raw)

    assert result.status_code == 502
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {
        "code": "provider_unavailable",
        "detail": "Não foi possível obter resposta do provedor de IA.",
    }
    assert marker not in result.text + repr(result.headers) + caplog.text + str(capsys.readouterr())
    spy.assert_called_once_with(
        marker, user_id=str(registry.owner_id), owner_id=registry.owner_id
    )


@pytest.mark.anyio
@pytest.mark.parametrize("invalid", [
    AssistantResult("texto", None),
    AssistantResult("texto", ExecutionMetadata(status="unknown")),
    AssistantResult("", ExecutionMetadata(status="success")),
    AssistantResult("   ", ExecutionMetadata(status="success")),
    AssistantResult(None, ExecutionMetadata(status="success")),
    AssistantResult("marcador-ficticio-A43", ExecutionMetadata(status="unknown")),
])
async def test_resultado_invalido_recebe_500_generico(
    client, registry, assistant, monkeypatch, invalid
):
    marker = "marcador-ficticio-A43"
    calls = 0

    def fake(*args, **kwargs):
        nonlocal calls
        calls += 1
        return invalid

    monkeypatch.setattr(assistant, "process_message_result", fake)
    key = generate_key()
    device = await enroll(client, registry, key)
    raw = body("Olá")
    headers = await proof(client, key, raw, device, path="/chat")

    result = await post_chat(client, headers, raw)

    assert result.status_code == 500
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"code": "internal_error", "detail": "Erro interno."}
    assert marker not in result.text
    assert calls == 1


@pytest.mark.anyio
async def test_falha_502_consome_cota(client, registry, assistant, monkeypatch):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise ProviderConnectionError("marcador-ficticio-A43")

    monkeypatch.setattr(assistant.provider, "generate_conversation_result", fail)
    key = generate_key()
    device = await enroll(client, registry, key)
    for _ in range(20):
        raw = body("Oi")
        headers = await proof(client, key, raw, device, path="/chat")
        result = await post_chat(client, headers, raw)
        assert result.status_code == 502

    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")
    blocked = await post_chat(client, headers, raw)
    assert blocked.status_code == 429
    assert calls == 20


@pytest.mark.anyio
@pytest.mark.parametrize("raw", [
    b'{"message":""}',
    b'{"message":123}',
    json.dumps({"message": "x" * 4001}, separators=(",", ":")).encode(),
    b"nao-e-json",
])
async def test_nao_autenticado_com_mensagem_invalida_recebe_401(
    client, assistant, monkeypatch, raw
):
    spy = spy_assistant(monkeypatch, assistant)

    result = await client.post("/chat", content=raw)

    assert result.status_code == 401
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"code": "unauthorized", "detail": "Autenticação recusada."}
    spy.assert_not_called()


@pytest.mark.anyio
async def test_enxurrada_anonima_nao_bloqueia_pedido_legitimo(
    client, registry, assistant, monkeypatch
):
    key = generate_key()
    device = await enroll(client, registry, key)
    spy = spy_assistant(monkeypatch, assistant)
    for _ in range(25):
        result = await client.post("/chat", content=b'{"message":""}')
        assert result.status_code == 401

    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")
    result = await post_chat(client, headers, raw)

    assert result.status_code == 200
    assert result.json() == {"response": "Resposta simulada: Oi"}
    spy.assert_called_once()


@pytest.mark.anyio
async def test_mensagem_invalida_autenticada_conta_na_cota(
    client, registry, assistant, monkeypatch
):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    key = generate_key()
    device = await enroll(client, registry, key)
    spy = spy_assistant(monkeypatch, assistant)
    invalid = b'{"message":""}'
    for _ in range(20):
        headers = await proof(client, key, invalid, device, path="/chat")
        result = await post_chat(client, headers, invalid)
        assert result.status_code == 400

    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")
    blocked = await post_chat(client, headers, raw)
    assert blocked.status_code == 429
    assert blocked.headers["cache-control"] == "no-store"
    assert blocked.json() == {"code": "rate_limited", "detail": "Limite de tentativas atingido."}
    spy.assert_not_called()

    now += 60
    headers = await proof(client, key, raw, device, path="/chat")
    allowed = await post_chat(client, headers, raw)
    assert allowed.status_code == 200
    spy.assert_called_once()


@pytest.mark.anyio
async def test_20_pedidos_autenticados_com_sucesso_e_21_recebe_429(
    client, registry, assistant, monkeypatch
):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    key = generate_key()
    device = await enroll(client, registry, key)
    spy = spy_assistant(monkeypatch, assistant)
    for _ in range(20):
        raw = body("Oi")
        headers = await proof(client, key, raw, device, path="/chat")
        result = await post_chat(client, headers, raw)
        assert result.status_code == 200

    raw = body("Oi")
    headers = await proof(client, key, raw, device, path="/chat")
    blocked = await post_chat(client, headers, raw)

    assert blocked.status_code == 429
    assert blocked.headers["cache-control"] == "no-store"
    assert blocked.json() == {"code": "rate_limited", "detail": "Limite de tentativas atingido."}
    assert spy.call_count == 20


@pytest.mark.anyio
async def test_cota_por_proprietario_isolada_e_compartilhada_entre_aparelhos(
    client, registry, assistant, monkeypatch
):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    other_registry = PairingRegistry(registry.storage, uuid4())
    app_b = create_app(assistant, other_registry)
    key_a = generate_key()
    device_a = await enroll(client, registry, key_a)
    invalid = b'{"message":""}'
    for _ in range(20):
        headers = await proof(client, key_a, invalid, device_a, path="/chat")
        assert (await post_chat(client, headers, invalid)).status_code == 400

    async with AsyncClient(transport=ASGITransport(app=app_b), base_url="http://test") as client_b:
        key_b = generate_key()
        device_b = await enroll(client_b, other_registry, key_b)
        raw_b = body("Oi")
        headers_b = await proof(client_b, key_b, raw_b, device_b, path="/chat")
        result_b = await post_chat(client_b, headers_b, raw_b)
        assert result_b.status_code == 200
        assert result_b.json() == {"response": "Resposta simulada: Oi"}

    raw_a = body("Oi")
    headers_a = await proof(client, key_a, raw_a, device_a, path="/chat")
    assert (await post_chat(client, headers_a, raw_a)).status_code == 429
    key_second = generate_key()
    device_second = await enroll(client, registry, key_second)
    headers_second = await proof(client, key_second, raw_a, device_second, path="/chat")
    assert (await post_chat(client, headers_second, raw_a)).status_code == 429


@pytest.mark.anyio
async def test_concorrencia_de_21_pedidos_autenticados_admite_20_e_recusa_1(
    client, registry, assistant, monkeypatch
):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    key = generate_key()
    device = await enroll(client, registry, key)
    raws = [body("Oi") for _ in range(21)]
    headers_list = [
        await proof(client, key, raw, device, path="/chat") for raw in raws
    ]
    assert len({headers["X-Elion-Challenge"] for headers in headers_list}) == 21
    calls = 0
    calls_lock = Lock()

    def fake_process(*args, **kwargs):
        nonlocal calls
        with calls_lock:
            calls += 1
        return AssistantResult("ok", ExecutionMetadata(status="success"))

    monkeypatch.setattr(assistant, "process_message_result", fake_process)
    responses = await asyncio.gather(
        *(post_chat(client, headers, raw) for headers, raw in zip(headers_list, raws))
    )

    statuses = [response.status_code for response in responses]
    assert statuses.count(200) == 20
    assert statuses.count(429) == 1
    assert calls == 20


@pytest.mark.anyio
async def test_replay_do_desafio_recusado_por_cota_recebe_401(
    client, registry, assistant, monkeypatch
):
    now = 100
    monkeypatch.setattr(chat_routes, "monotonic", lambda: now)
    key = generate_key()
    device = await enroll(client, registry, key)
    spy = spy_assistant(monkeypatch, assistant)
    for _ in range(20):
        raw = body("Oi")
        headers = await proof(client, key, raw, device, path="/chat")
        assert (await post_chat(client, headers, raw)).status_code == 200

    rejected_raw = body("Oi")
    rejected_headers = await proof(client, key, rejected_raw, device, path="/chat")
    rejected = await post_chat(client, rejected_headers, rejected_raw)
    assert rejected.status_code == 429
    assert spy.call_count == 20

    replay = await post_chat(client, rejected_headers, rejected_raw)
    assert replay.status_code == 401
    assert replay.headers["cache-control"] == "no-store"
    assert replay.json() == {"code": "unauthorized", "detail": "Autenticação recusada."}
    assert spy.call_count == 20


@pytest.mark.anyio
async def test_sem_registro_de_pareamento_responde_503(
    assistant, monkeypatch
):
    app = create_app(assistant, None)
    spy = spy_assistant(monkeypatch, assistant)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        result = await http.post("/chat", content=body("Oi"))
        assert result.status_code == 503
        assert result.headers["cache-control"] == "no-store"
        assert result.json() == {"code": "service_unavailable", "detail": "Serviço indisponível."}
        assert (await http.get("/health")).status_code == 200
    spy.assert_not_called()


@pytest.mark.anyio
async def test_admissao_recusa_chat_quando_nao_aceita(
    registry, assistant, monkeypatch
):
    tracker = WorkTracker()
    tracker.accepting = True
    app = create_app(assistant, registry)
    app.add_middleware(AdmissionMiddleware, tracker=tracker)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        key = generate_key()
        device = await enroll(http, registry, key)
        raw = body("Oi")
        headers = await proof(http, key, raw, device, path="/chat")
        spy = spy_assistant(monkeypatch, assistant)

        tracker.accepting = False
        rejected = await http.post("/chat", headers=headers, content=raw)
        assert rejected.status_code == 503
        assert rejected.json() == {"code": "service_unavailable", "detail": "Serviço indisponível."}
        spy.assert_not_called()

        tracker.accepting = True
        accepted = await http.post("/chat", headers=headers, content=raw)
        assert accepted.status_code == 200
        spy.assert_called_once()


@pytest.mark.anyio
async def test_admissao_rastreia_chat_em_andamento(registry, assistant, monkeypatch):
    tracker = WorkTracker()
    tracker.accepting = True
    app = create_app(assistant, registry)
    app.add_middleware(AdmissionMiddleware, tracker=tracker)
    loop = asyncio.get_running_loop()
    started = asyncio.Event()
    release = Event()
    original = assistant.process_message_result

    def blocked(*args, **kwargs):
        loop.call_soon_threadsafe(started.set)
        assert release.wait(10)
        return original(*args, **kwargs)

    monkeypatch.setattr(assistant, "process_message_result", blocked)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        key = generate_key()
        device = await enroll(http, registry, key)
        raw = body("Oi")
        headers = await proof(http, key, raw, device, path="/chat")
        task = asyncio.create_task(http.post("/chat", headers=headers, content=raw))
        try:
            await asyncio.wait_for(started.wait(), 5)
            assert tracker.pending
        finally:
            release.set()
        result = await task
        assert result.status_code == 200
        await asyncio.wait_for(tracker.drain(), 5)
        assert not tracker.pending
