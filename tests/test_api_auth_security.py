import asyncio
import logging
import sqlite3
from uuid import uuid4

import pytest
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.exceptions import RequestValidationError
from httpx import ASGITransport, AsyncClient

from elion.interfaces.api import auth_routes

from test_api_auth import generate_key, public_bytes
from test_api_auth_routes import anyio_backend, client, proof, registry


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
    assert result.json() == {"detail": "Requisição inválida."}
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
    assert response.json() == {"detail": "Requisição inválida."}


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
    assert response.json() == {"detail": "Requisição inválida."}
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


async def test_cancelamento_libera_reserva(client):
    reading = asyncio.Event()

    async def stream():
        reading.set()
        await asyncio.Event().wait()
        yield b""

    task = asyncio.create_task(client.post("/auth/check", content=stream()))
    await asyncio.wait_for(reading.wait(), timeout=5)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    for expected in [400] * 5 + [429]:
        assert (await client.post("/auth/check")).status_code == expected
