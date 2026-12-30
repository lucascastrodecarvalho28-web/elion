import asyncio
import logging
import sqlite3
from threading import Event, Lock
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from httpx import ASGITransport, AsyncClient

from elion.interfaces.api import auth_routes
from elion.interfaces.api import app as app_module
from elion.interfaces.api.app import create_app

from test_api_auth import generate_key, public_bytes
from test_api_auth_routes import anyio_backend, client, enroll, proof, registry


pytestmark = pytest.mark.anyio
MARKER = "segredo-ficticio-A33"


@pytest.mark.parametrize("field", [
    "user_id", "owner_id", "session_id", "telegram_id", "role", "is_admin",
    "method", "path", "body",
])
async def test_campos_extras_recusados(client, field):
    data = {"purpose": "pair", "public_key": public_bytes(generate_key()).hex(), field: MARKER}
    result = await client.post("/auth/challenge", json=data)
    assert result.status_code == 400
    assert result.json() == {"code": "invalid_request", "detail": "Requisição inválida."}
    assert result.headers["cache-control"] == "no-store"
    assert (await client.post("/auth/check", json={field: MARKER})).status_code == 400
    assert (await client.post("/auth/pair", json={field: MARKER})).status_code == 400


@pytest.mark.parametrize("path", ["/auth/challenge", "/auth/pair", "/auth/check"])
async def test_limite_inclusive_em_blocos(client, path):
    async def chunks():
        yield b"x" * 8192
        yield b"y"

    result = await client.post(path, content=chunks())
    assert result.status_code == 413
    assert result.headers["cache-control"] == "no-store"
    assert (await client.post(path, content=b"x" * 8192)).status_code == 400


async def test_limite_de_tentativas(client, registry):
    key = generate_key()
    registry.issue()
    for expected in [401] * 5 + [429]:
        body = b"AAAA-AAAA-AAAA-AAAA"
        headers = await proof(client, key, body)
        response = await client.post("/auth/pair", content=body, headers=headers)
        assert response.status_code == expected
    assert registry.list_devices() == []
    assert (await client.get("/health")).status_code == 200


@pytest.mark.parametrize("failure, status", [(sqlite3.OperationalError, 503), (RuntimeError, 500)])
async def test_excecao_interna_sanitizada(client, registry, monkeypatch, caplog, capsys, failure, status):
    def fail(_):
        raise failure(MARKER)

    caplog.set_level(logging.DEBUG)
    monkeypatch.setattr(registry.storage, "list_devices", fail)
    data = {"purpose": "authenticate", "device_id": str(uuid4())}
    response = await client.post("/auth/challenge", json=data)
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert MARKER not in response.text + caplog.text + str(capsys.readouterr())
    assert all(record.exc_info is None for record in caplog.records)
    assert (await client.get("/health")).status_code == 200


async def test_validacao_sem_eco_de_segredo(client, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    response = await client.post("/auth/challenge", json={"purpose": MARKER})
    assert response.status_code == 400
    assert MARKER not in response.text + caplog.text + str(capsys.readouterr())
    assert response.json() == {"code": "invalid_request", "detail": "Requisição inválida."}


async def test_health_falha_interna_sanitizada(client, monkeypatch, caplog, capsys):
    def fail():
        raise RuntimeError(MARKER)

    monkeypatch.setattr(app_module, "HealthResponse", fail)
    caplog.set_level(logging.DEBUG)

    response = await client.get("/health")

    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": "internal_error", "detail": "Erro interno."}
    assert MARKER not in response.text + repr(response.headers) + caplog.text + str(capsys.readouterr())


async def test_rota_desconhecida_sanitizada_sem_eco(client, caplog, capsys):
    caplog.set_level(logging.DEBUG)
    response = await client.post(
        "/desconhecida?x=" + MARKER,
        headers={"X-Elion-Signature": MARKER},
        content=MARKER.encode(),
    )

    assert response.status_code == 404
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": "not_found", "detail": "Rota inexistente."}
    server_logs = "\n".join(
        record.getMessage()
        for record in caplog.records
        if not record.name.startswith("httpx")
    )
    assert MARKER not in response.text + repr(response.headers) + server_logs + str(capsys.readouterr())


async def test_rota_fora_da_ponte_falha_sanitizada(registry, caplog, capsys):
    app = create_app(Mock(), registry)

    @app.get("/extra")
    async def extra():
        raise RuntimeError(MARKER)

    caplog.set_level(logging.DEBUG)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.get("/extra")

    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": "internal_error", "detail": "Erro interno."}
    assert MARKER not in response.text + repr(response.headers) + caplog.text + str(capsys.readouterr())


@pytest.mark.parametrize("path, status", [
    ("/auth/challenge", 400),
    ("/auth/pair", 400),
    ("/auth/check", 400),
    ("/chat", 401),
])
async def test_entrada_e_assinatura_sem_eco(client, caplog, capsys, path, status):
    caplog.set_level(logging.DEBUG)
    headers = {
        "X-Elion-Device-Id": MARKER,
        "X-Elion-Challenge": MARKER,
        "X-Elion-Signature": MARKER,
        "X-Elion-Public-Key": MARKER,
    }

    response = await client.post(path, headers=headers, content=MARKER.encode())

    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    expected = (
        {"code": "invalid_request", "detail": "Requisição inválida."}
        if status == 400
        else {"code": "unauthorized", "detail": "Autenticação recusada."}
    )
    assert response.json() == expected
    assert MARKER not in response.text + repr(response.headers) + caplog.text + str(capsys.readouterr())


async def test_pair_falha_interna_sanitizada(client, registry, monkeypatch, caplog, capsys):
    key = generate_key()
    code = registry.issue().encode()
    headers = await proof(client, key, code)

    def fail(*args, **kwargs):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(registry, "pair", fail)
    caplog.set_level(logging.DEBUG)
    response = await client.post("/auth/pair", headers=headers, content=code)

    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": "internal_error", "detail": "Erro interno."}
    assert MARKER not in response.text + caplog.text + str(capsys.readouterr())


async def test_check_falha_interna_sanitizada(client, registry, monkeypatch, caplog, capsys):
    key = generate_key()
    device = await enroll(client, registry, key)
    headers = await proof(client, key, b"", device)

    def fail(*args, **kwargs):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(auth_routes, "authenticate", fail)
    caplog.set_level(logging.DEBUG)
    response = await client.post("/auth/check", headers=headers)

    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": "internal_error", "detail": "Erro interno."}
    assert MARKER not in response.text + caplog.text + str(capsys.readouterr())


async def test_chat_falha_interna_sanitizada(registry, monkeypatch, caplog, capsys):
    assistant = Mock()
    app = create_app(assistant, registry)
    marker = MARKER
    calls = 0

    def fail(*args, **kwargs):
        nonlocal calls
        calls += 1
        raise RuntimeError(marker)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        key = generate_key()
        device = await enroll(http, registry, key)
        raw = b'{"request_id":"00000000-0000-4000-8000-000000000001","message":"Oi"}'
        headers = await proof(http, key, raw, device, path="/chat")
        monkeypatch.setattr(assistant, "process_message_result", fail)
        caplog.set_level(logging.DEBUG)
        response = await http.post("/chat", headers=headers, content=raw)

    assert response.status_code == 500
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": "internal_error", "detail": "Erro interno."}
    assert calls == 1
    assert marker not in response.text + repr(response.headers) + caplog.text + str(capsys.readouterr())


def client_with_dependency(registry, dependency):
    app = FastAPI(dependencies=[Depends(dependency)])
    auth_routes.install_auth_routes(app, registry)
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://test")


@pytest.mark.parametrize("case, status", [("automatic", 422), ("validation", 422), ("http", 400)])
async def test_erros_do_framework_sem_eco(case, status, registry, caplog, capsys):
    async def validate(x_count: int = Header()):
        if case == "validation":
            raise RequestValidationError([{"msg": MARKER, "input": MARKER}], body=MARKER)
        raise HTTPException(400, detail=MARKER, headers={"X-Error": MARKER})

    caplog.set_level(logging.DEBUG)
    headers = {"X-Count": MARKER if case == "automatic" else "1"}
    # ASGITransport propaga exceções por padrão, inclusive após enviar a resposta.
    async with client_with_dependency(registry, validate) as http:
        response = await http.post("/auth/check", headers=headers)
    assert response.status_code == status
    assert response.json() == {"code": "invalid_request", "detail": "Requisição inválida."}
    assert response.headers["cache-control"] == "no-store"
    assert MARKER not in response.text + repr(response.headers) + caplog.text + str(capsys.readouterr())
    assert all(record.exc_info is None for record in caplog.records)


@pytest.mark.parametrize("options, status", [
    ({"params": {"q": "x"}}, 400),
    ({"content": b"x" * 8193}, 413),
])
async def test_recusas_precoces_contam_por_rota(client, monkeypatch, options, status):
    now = 100
    monkeypatch.setattr(auth_routes, "monotonic", lambda: now)
    for _ in range(5):
        assert (await client.post("/auth/check", **options)).status_code == status
    now += 59
    assert (await client.post("/auth/check", **options)).status_code == 429
    assert (await client.post("/auth/pair", **options)).status_code == status
    now += 1
    assert (await client.post("/auth/check", **options)).status_code == status


async def test_pendentes_nao_expiram_e_falhas_contam_desde_o_fim(registry, monkeypatch):
    now = 100
    monkeypatch.setattr(auth_routes, "monotonic", lambda: now)
    ready = asyncio.Event()
    release = asyncio.Event()
    started = 0

    async def hold():
        nonlocal started
        started += 1
        if started == 5:
            ready.set()
        if started <= 5:
            await release.wait()
        raise RuntimeError(MARKER)

    async with client_with_dependency(registry, hold) as http:
        tasks = [asyncio.create_task(http.post("/auth/check")) for _ in range(5)]
        try:
            await asyncio.wait_for(ready.wait(), timeout=5)
            now += 60
            assert (await http.post("/auth/check")).status_code == 429
            assert started == 5
        finally:
            release.set()
            results = await asyncio.gather(*tasks)
        assert all(result.status_code == 500 for result in results)
        now += 59
        assert (await http.post("/auth/check")).status_code == 429
        now += 1
        assert (await http.post("/auth/check")).status_code == 500


@pytest.mark.parametrize("path", ["/auth/pair", "/auth/check"])
async def test_cancelamento_na_leitura_libera_reserva(client, path):
    reading = asyncio.Event()

    async def stream():
        reading.set()
        await asyncio.Event().wait()
        yield b""

    task = asyncio.create_task(client.post(path, content=stream()))
    await asyncio.wait_for(reading.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for expected in [400] * 5 + [429]:
        assert (await client.post(path)).status_code == expected


@pytest.mark.parametrize("path", ["/auth/pair", "/auth/check"])
async def test_cancelamento_durante_verificacao_mantem_reserva(
    client, registry, monkeypatch, path
):
    key = generate_key()
    if path == "/auth/pair":
        device = None
        body = registry.issue().encode()
        target = "verify"
    else:
        device = await enroll(client, registry, key)
        body = b""
        target = "authenticate"

    headers = [await proof(client, key, body, device) for _ in range(6)]
    original = getattr(auth_routes, target)
    loop = asyncio.get_running_loop()
    full = asyncio.Event()
    release = Event()
    lock = Lock()
    active = peak = 0

    def hold(*args, **kwargs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
            position = active
            if position == 5:
                loop.call_soon_threadsafe(full.set)
        try:
            if position <= 5:
                assert release.wait(timeout=10)
            return original(*args, **kwargs)
        finally:
            with lock:
                active -= 1

    monkeypatch.setattr(auth_routes, target, hold)

    async def submit(index):
        return await client.post(path, headers=headers[index], content=body)

    tasks = [asyncio.create_task(submit(i)) for i in range(5)]
    try:
        await asyncio.wait_for(full.wait(), timeout=5)
        assert (await submit(5)).status_code == 429
        # Entregue o cancelamento ao middleware. O Starlette ainda pode
        # aguardar a thread ao encerrar o grupo de tarefas ASGI.
        cancelled = asyncio.Event()
        assert tasks[0].cancel()
        loop.call_soon(cancelled.set)
        await cancelled.wait()
        assert active == 5
        assert (await submit(5)).status_code == 429
        assert peak == 5
    finally:
        release.set()
        results = await asyncio.gather(*tasks, return_exceptions=True)
    assert isinstance(results[0], asyncio.CancelledError)
    assert active == 0
    assert all(result.status_code in (200, 201, 401) for result in results[1:])
    assert (await submit(5)).status_code == (401 if device is None else 200)
