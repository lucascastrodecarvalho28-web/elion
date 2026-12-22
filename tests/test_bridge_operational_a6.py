"""Teste operacional ignorado por padrão: ponte Android A.6 local.

Só roda quando ELION_A6_SERVER_URL está definida e o servidor local com
provedor simulado está no ar. Não acessa serviço real. O código de
pareamento é passado por variável de ambiente apenas para o aparelho de teste
deste teste; o script de linha de comando usa getpass, nunca argumento.
"""

import hashlib
import json
import os

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE_URL = os.getenv("ELION_A6_SERVER_URL")

pytestmark = pytest.mark.skipif(
    not BASE_URL,
    reason="ELION_A6_SERVER_URL não configurada.",
)


def post(path, body, headers=None):
    import urllib.error
    import urllib.request

    req = urllib.request.Request(
        BASE_URL + path,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8") or "{}")


def signed_message(device_id, nonce_hex, purpose, method, path, body):
    fields = [
        "elion-v1",
        device_id,
        nonce_hex,
        purpose,
        method,
        path,
        hashlib.sha256(body).hexdigest(),
    ]
    return json.dumps(fields, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def test_health_local():
    import urllib.request

    with urllib.request.urlopen(BASE_URL + "/health", timeout=5) as response:
        assert response.status == 200
        assert json.loads(response.read().decode("utf-8")) == {"status": "ok"}


def test_pareamento_recusa_sem_codigo_valido():
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    ).hex()
    status, result = post(
        "/auth/challenge",
        json.dumps({"purpose": "pair", "public_key": public}, separators=(",", ":")).encode(),
    )
    assert status == 200
    device_id = result["device_id"]
    body = b"XXXX-XXXX-XXXX-XXXX"
    message = signed_message(device_id, result["challenge"], "pair", "POST", "/auth/pair", body)
    signature = key.sign(message, ec.ECDSA(hashes.SHA256())).hex()
    status, _ = post(
        "/auth/pair",
        body,
        {
            "X-Elion-Device-Id": device_id,
            "X-Elion-Challenge": result["challenge"],
            "X-Elion-Signature": signature,
            "X-Elion-Public-Key": public,
        },
    )
    assert status == 401
