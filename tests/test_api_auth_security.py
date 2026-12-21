import logging
import sqlite3
from uuid import uuid4

import pytest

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
