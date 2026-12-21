from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from elion.interfaces.api.app import create_app
from elion.interfaces.api.auth_storage import AuthStorage, Challenge
from elion.interfaces.api.pairing import PairingRegistry
from test_api_auth import generate_key, public_bytes, sign


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
def registry(tmp_path):
    return PairingRegistry(AuthStorage(tmp_path / "auth.db"), uuid4())


@pytest.fixture
async def client(registry, anyio_backend):
    app = create_app(Mock(), registry)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        yield http


async def proof(client, key, body, device=None, method="POST", path=None):
    public = public_bytes(key).hex()
    if device is None:
        data = {"purpose": "pair", "public_key": public}
        path = path or "/auth/pair"
    else:
        data = {"purpose": "authenticate", "device_id": device}
        path = path or "/auth/check"
    response = await client.post("/auth/challenge", json=data)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    payload = response.json()
    assert set(payload) == {"device_id", "challenge", "expires_in"}
    assert payload["expires_in"] == 60
    challenge = Challenge(UUID(payload["device_id"]), bytes.fromhex(payload["challenge"]))
    signature = sign(key, challenge, data["purpose"], method, path, body)
    headers = {
        "X-Elion-Device-Id": payload["device_id"],
        "X-Elion-Challenge": payload["challenge"],
        "X-Elion-Signature": signature.hex(),
    }
    if device is None:
        headers["X-Elion-Public-Key"] = public
    return headers


async def enroll(client, registry, key):
    body = registry.issue().encode()
    headers = await proof(client, key, body)
    result = await client.post("/auth/pair", headers=headers, content=body)
    assert result.status_code == 201
    assert result.headers["cache-control"] == "no-store"
    assert result.json() == {"paired": True, "device_id": headers["X-Elion-Device-Id"]}
    return result.json()["device_id"]


@pytest.mark.anyio
async def test_fluxo_completo_e_replay(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    headers = await proof(client, key, b"{}", device)
    headers["X-Owner-Id"] = str(uuid4())
    result = await client.post("/auth/check", headers=headers, content=b"{}")
    assert result.status_code == 200
    assert result.json() == {"authenticated": True}
    assert result.headers["cache-control"] == "no-store"
    replay = await client.post("/auth/check", headers=headers, content=b"{}")
    assert replay.status_code == 401
    assert replay.headers["cache-control"] == "no-store"


@pytest.mark.anyio
async def test_assinatura_usa_metodo_caminho_e_bytes_recebidos(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    for options in ({"method": "GET"}, {"path": "/auth/pair"}, {"body": b"{ }"}):
        headers = await proof(client, key, device=device, **({"body": b"{}"} | options))
        result = await client.post("/auth/check", headers=headers, content=b"{}")
        assert result.status_code == 401


@pytest.mark.anyio
async def test_mesma_recusa_para_aparelho_desconhecido_revogado_e_prova_invalida(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    headers = await proof(client, generate_key(), b"", device)
    invalid = await client.post("/auth/check", headers=headers)
    assert invalid.status_code == 401
    assert registry.revoke(UUID(device))
    for identifier in (device, str(uuid4())):
        data = {"purpose": "authenticate", "device_id": identifier}
        result = await client.post("/auth/challenge", json=data)
        assert result.status_code == 401
        assert result.json() == invalid.json()


@pytest.mark.anyio
async def test_codigo_consumido_incorreto_e_expirado(client, registry, monkeypatch):
    key = generate_key()
    monkeypatch.setattr(registry.storage, "clock", lambda: 1000)
    code = registry.issue().encode()

    async def submit(body):
        headers = await proof(client, key, body)
        return await client.post("/auth/pair", headers=headers, content=body)

    assert (await submit(code)).status_code == 201
    consumed = await submit(code)
    expired_code = registry.issue().encode()
    wrong = await submit(code)
    monkeypatch.setattr(registry.storage, "clock", lambda: 1300)
    expired = await submit(expired_code)
    assert consumed.status_code == wrong.status_code == expired.status_code == 401
    assert consumed.json() == wrong.json() == expired.json()


@pytest.mark.anyio
async def test_pareamento_assina_codigo_e_rota_efetivos(client, registry):
    key = generate_key()
    code = registry.issue().encode()
    for options in ({"path": "/auth/check"}, {"method": "GET"}, {"body": b"outro"}):
        headers = await proof(client, key, **({"body": code} | options))
        result = await client.post("/auth/pair", headers=headers, content=code)
        assert result.status_code == 401
        assert code not in result.content
    assert registry.list_devices() == []


@pytest.mark.anyio
async def test_troca_de_proprietario_recusa_desafio_anterior_e_nova_emissao(client, registry):
    key = generate_key()
    device = await enroll(client, registry, key)
    headers = await proof(client, key, b"", device)
    other = PairingRegistry(registry.storage, uuid4())
    app = create_app(Mock(), other)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        assert (await http.post("/auth/check", headers=headers)).status_code == 401
        data = {"purpose": "authenticate", "device_id": device}
        assert (await http.post("/auth/challenge", json=data)).status_code == 401
