"""Validacao local da ponte Android (A.6) contra o servidor em 127.0.0.1:8000.

Uso: python scripts/validar_ponte_a6.py

O codigo de pareamento e lido do terminal interativo (getpass), nunca por
argumento. A chave privada do aparelho de teste fica apenas em memoria e nao
e gravada nem impressa. A saida imprime apenas status HTTP e campos seguros
(paired, device_id, response, detail). O script nunca imprime codigo,
assinatura, nonce, chave nem cabecalho completo. O device_id e impresso para
permitir a revogacao.
"""

import getpass
import hashlib
import json
import sys
from urllib import error, request
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE_URL = "http://127.0.0.1:8000"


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


def public_key_hex(key):
    return key.public_key().public_bytes(
        serialization.Encoding.X962,
        serialization.PublicFormat.UncompressedPoint,
    ).hex()


def sign(key, message):
    return key.sign(message, ec.ECDSA(hashes.SHA256())).hex()


def post(path, body, headers=None):
    req = request.Request(
        BASE_URL + path,
        data=body,
        method="POST",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with request.urlopen(req, timeout=10) as response:
            status = response.status
            raw = response.read()
    except error.HTTPError as exc:
        status = exc.code
        raw = exc.read()
    try:
        payload = json.loads(raw.decode("utf-8")) if raw else {}
    except (UnicodeDecodeError, ValueError):
        payload = {}
    return status, payload


def health():
    try:
        with request.urlopen(BASE_URL + "/health", timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
            print(f"health: status={response.status} status_field={payload.get('status')}")
            return response.status
    except error.HTTPError as exc:
        print(f"health: status={exc.code}")
        return exc.code
    except error.URLError:
        print("health: sem resposta")
        return 0


def challenge(payload):
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    status, result = post("/auth/challenge", data)
    if status != 200:
        raise SystemExit(f"challenge falhou: status={status} detail={result.get('detail')}")
    return result["device_id"], result["challenge"]


def pair(key, code):
    public = public_key_hex(key)
    device_id, nonce = challenge({"purpose": "pair", "public_key": public})
    body = code.encode("utf-8")
    message = signed_message(device_id, nonce, "pair", "POST", "/auth/pair", body)
    headers = {
        "X-Elion-Device-Id": device_id,
        "X-Elion-Challenge": nonce,
        "X-Elion-Signature": sign(key, message),
        "X-Elion-Public-Key": public,
    }
    status, result = post("/auth/pair", body, headers)
    print(f"pareamento: status={status} paired={result.get('paired')} device_id={result.get('device_id')}")
    if status != 201:
        raise SystemExit(f"pareamento falhou: status={status}")
    return result["device_id"]


def authenticated_headers(key, device_id, path, body):
    device_id, nonce = challenge({"purpose": "authenticate", "device_id": device_id})
    message = signed_message(device_id, nonce, "authenticate", "POST", path, body)
    return {
        "X-Elion-Device-Id": device_id,
        "X-Elion-Challenge": nonce,
        "X-Elion-Signature": sign(key, message),
    }


def chat_body(message, request_id):
    return json.dumps(
        {"request_id": request_id, "message": message},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def post_chat(key, device_id, body, headers=None):
    if headers is None:
        headers = authenticated_headers(key, device_id, "/chat", body)
    return post("/chat", body, headers)


def main():
    if health() != 200:
        return 1

    code = getpass.getpass("Codigo de pareamento: ").strip()
    if not code:
        print("codigo vazio", file=sys.stderr)
        return 2

    key = ec.generate_private_key(ec.SECP256R1())
    device_id = pair(key, code)

    request_id = str(uuid4())
    body = chat_body("Olá", request_id)
    first_headers = authenticated_headers(key, device_id, "/chat", body)
    first_status, first = post_chat(key, device_id, body, headers=first_headers)
    print(f"chat: status={first_status} response={first.get('response')} detail={first.get('detail')}")

    replay_status, replay = post_chat(key, device_id, body)
    print(
        f"reenvio idempotente: status={replay_status} response={replay.get('response')} "
        f"detail={replay.get('detail')}"
    )

    conflict_body = chat_body("Outra", request_id)
    conflict_status, conflict = post_chat(key, device_id, conflict_body)
    print(f"corpo diferente: status={conflict_status} detail={conflict.get('detail')}")

    replay_challenge_status, _ = post_chat(key, device_id, body, headers=first_headers)
    print(f"replay do desafio: status={replay_challenge_status}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
