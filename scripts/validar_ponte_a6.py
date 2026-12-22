"""Validacao local da ponte Android (A.6) contra o servidor em 127.0.0.1:8000.

Uso: python scripts/validar_ponte_a6.py

O codigo de pareamento e lido do terminal interativo protegido (getpass), nunca
por argumento e nunca sem protecao de eco. A chave privada do aparelho de teste
fica apenas em memoria. A saida imprime apenas status HTTP e campos seguros e
resumidos; nunca imprime codigo, assinatura, nonce, chave, cabecalho completo,
nem response ou detail crus do servidor. Qualquer divergencia do esperado
termina com codigo de erro.
"""

import getpass
import hashlib
import json
import os
import re
import subprocess
import sys
import warnings
from pathlib import Path
from urllib import error, request
from uuid import uuid4

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE_URL = "http://127.0.0.1:8000"
ROOT = Path(__file__).resolve().parents[1]
EXPECTED_CHAT = "Resposta simulada: Olá"
EXPECTED_CONFLICT = "Requisição em conflito."
UUID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
NONCE_PATTERN = re.compile(r"^[0-9a-f]{64}$")
HEX_PATTERN = re.compile(r"^[0-9a-f]+$")


class Failure(Exception):
    pass


def valid_device_id(value):
    return isinstance(value, str) and UUID_PATTERN.fullmatch(value) is not None


def valid_nonce(value):
    return isinstance(value, str) and NONCE_PATTERN.fullmatch(value) is not None


def der_length(data, pos):
    if pos >= len(data):
        return None, pos
    first = data[pos]
    if first < 0x80:
        return first, pos + 1
    if first == 0x80:
        return None, pos
    count = first & 0x7F
    if count == 0 or count > 2 or pos + 1 + count > len(data):
        return None, pos
    length_bytes = data[pos + 1 : pos + 1 + count]
    if length_bytes[0] == 0:
        return None, pos
    length = int.from_bytes(length_bytes, "big")
    if length < 0x80:
        return None, pos
    return length, pos + 1 + count


def valid_der_signature(data):
    if not isinstance(data, bytes) or not 8 <= len(data) <= 72 or data[0] != 0x30:
        return False
    sequence_length, pos = der_length(data, 1)
    if sequence_length is None or pos + sequence_length != len(data):
        return False
    end = pos + sequence_length
    for _ in range(2):
        if pos >= end or data[pos] != 0x02:
            return False
        integer_length, pos = der_length(data, pos + 1)
        if integer_length is None or integer_length < 1 or pos + integer_length > end:
            return False
        integer = data[pos : pos + integer_length]
        if integer[0] & 0x80:
            return False
        if integer_length > 1 and integer[0] == 0 and not (integer[1] & 0x80):
            return False
        pos += integer_length
    return pos == end


def valid_signature(value):
    if not isinstance(value, str) or not value or len(value) > 144 or HEX_PATTERN.fullmatch(value) is None:
        return False
    return valid_der_signature(bytes.fromhex(value))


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


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def safe_text_summary(name, value):
    if not isinstance(value, str):
        return f"{name}_present={value is not None} {name}_type={type(value).__name__}"
    return f"{name}_len={len(value)} {name}_sha256={digest(value)}"


def safe_payload_summary(payload):
    parts = []
    if "paired" in payload:
        parts.append(f"paired={payload.get('paired') is True}")
    if "device_id" in payload:
        parts.append(f"device_id_valid={valid_device_id(payload.get('device_id'))}")
    if "challenge" in payload:
        parts.append(f"challenge_valid={valid_nonce(payload.get('challenge'))}")
    if "response" in payload:
        parts.append(safe_text_summary("response", payload.get("response")))
    if "detail" in payload:
        parts.append(safe_text_summary("detail", payload.get("detail")))
    return " ".join(parts) if parts else "sem_campos"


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
    except (UnicodeDecodeError, ValueError, RecursionError):
        payload = {}
    if not isinstance(payload, dict):
        payload = {}
    return status, payload


def expect(condition, message):
    if not condition:
        raise Failure(message)


def health():
    try:
        with request.urlopen(BASE_URL + "/health", timeout=5) as response:
            payload = json.loads(response.read().decode("utf-8"))
            status = response.status
    except error.HTTPError as exc:
        print(f"health: status={exc.code}")
        raise Failure("health retornou erro")
    except (error.URLError, OSError, ValueError):
        print("health: sem resposta")
        raise Failure("health sem resposta")
    expect(status == 200, f"health status inesperado: {status}")
    expect(isinstance(payload, dict) and payload.get("status") == "ok", "health status_field inesperado")
    print(f"health: status={status} status_field=ok")


def challenge(payload):
    data = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    status, result = post("/auth/challenge", data)
    print(f"challenge: status={status} {safe_payload_summary(result)}")
    expect(status == 200, f"challenge status inesperado: {status}")
    device_id = result.get("device_id")
    nonce = result.get("challenge")
    expect(valid_device_id(device_id), "challenge com device_id invalido")
    expect(valid_nonce(nonce), "challenge com challenge invalido")
    return device_id, nonce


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
    print(f"pareamento: status={status} {safe_payload_summary(result)}")
    expect(status == 201, f"pareamento status inesperado: {status}")
    expect(result.get("paired") is True, "pareamento nao confirmou paired=True")
    expect(valid_device_id(result.get("device_id")), "pareamento retornou device_id invalido")
    expect(result.get("device_id") == device_id, "pareamento retornou device_id divergente")
    return device_id


def authenticated_headers(key, device_id, path, body):
    device_id, nonce = challenge({"purpose": "authenticate", "device_id": device_id})
    message = signed_message(device_id, nonce, "authenticate", "POST", path, body)
    signature = sign(key, message)
    expect(valid_signature(signature), "assinatura local invalida")
    return {
        "X-Elion-Device-Id": device_id,
        "X-Elion-Challenge": nonce,
        "X-Elion-Signature": signature,
    }


def chat_body(message, request_id):
    return json.dumps(
        {"request_id": request_id, "message": message},
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")


def post_chat(body, headers):
    return post("/chat", body, headers)


def revoke(device_id):
    owner = os.getenv("ELION_PAIRING_OWNER_ID")
    expect(isinstance(owner, str) and bool(owner.strip()), "ELION_PAIRING_OWNER_ID ausente")
    env = os.environ.copy()
    pythonpath = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = str(ROOT / "src") + (os.pathsep + pythonpath if pythonpath else "")
    completed = subprocess.run(
        [sys.executable, str(ROOT / "main_pairing.py"), "revoke", device_id],
        cwd=os.getcwd(),
        env=env,
        capture_output=True,
        text=True,
        timeout=30,
    )
    print(f"revogacao: revoke_exit={completed.returncode}")
    expect(completed.returncode == 0, f"revogacao falhou: exit={completed.returncode}")


def read_code():
    if not sys.stdin.isatty():
        print("erro: terminal protegido indisponivel", file=sys.stderr)
        raise Failure("terminal sem protecao de eco")
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", getpass.GetPassWarning)
            code = getpass.getpass("Codigo de pareamento: ").strip()
    except (getpass.GetPassWarning, EOFError, KeyboardInterrupt):
        print("erro: terminal sem protecao de eco", file=sys.stderr)
        raise Failure("terminal sem protecao de eco")
    return code


def run():
    health()

    code = read_code()
    expect(bool(code), "codigo vazio")

    key = ec.generate_private_key(ec.SECP256R1())
    device_id = pair(key, code)

    request_id = str(uuid4())
    body = chat_body("Olá", request_id)
    first_headers = authenticated_headers(key, device_id, "/chat", body)
    first_status, first = post_chat(body, first_headers)
    first_response = first.get("response")
    print(f"chat: status={first_status} {safe_payload_summary(first)}")
    expect(first_status == 200, f"chat status inesperado: {first_status}")
    expect(isinstance(first_response, str) and bool(first_response), "chat sem resposta")
    expect(first_response == EXPECTED_CHAT, "chat com resposta divergente do provedor simulado")

    replay_status, replay = post_chat(body, authenticated_headers(key, device_id, "/chat", body))
    replay_response = replay.get("response")
    same_response = replay_response == first_response
    print(
        f"reenvio idempotente: status={replay_status} {safe_payload_summary(replay)} "
        f"same_response={same_response}"
    )
    expect(replay_status == 200, f"reenvio idempotente status inesperado: {replay_status}")
    expect(same_response, "reenvio idempotente retornou resposta diferente")

    conflict_body = chat_body("Outra", request_id)
    conflict_headers = authenticated_headers(key, device_id, "/chat", conflict_body)
    conflict_status, conflict = post_chat(conflict_body, conflict_headers)
    print(f"corpo diferente: status={conflict_status} {safe_payload_summary(conflict)}")
    expect(conflict_status == 409, f"corpo diferente status inesperado: {conflict_status}")
    expect(conflict.get("detail") == EXPECTED_CONFLICT, "corpo diferente detail divergente")

    replay_challenge_status, replay_challenge = post_chat(body, first_headers)
    print(
        f"replay do desafio: status={replay_challenge_status} "
        f"{safe_payload_summary(replay_challenge)}"
    )
    expect(replay_challenge_status == 401, f"replay do desafio status inesperado: {replay_challenge_status}")

    pending_body = chat_body("Olá após revogar", str(uuid4()))
    pending_headers = authenticated_headers(key, device_id, "/chat", pending_body)
    revoke(device_id)

    refused_chat_status, refused_chat = post_chat(pending_body, pending_headers)
    print(f"recusa apos revogar: chat_status={refused_chat_status} {safe_payload_summary(refused_chat)}")
    expect(refused_chat_status == 401, f"chat apos revogar status inesperado: {refused_chat_status}")

    refused_challenge_status, refused_challenge = post(
        "/auth/challenge",
        json.dumps({"purpose": "authenticate", "device_id": device_id}, separators=(",", ":")).encode("utf-8"),
    )
    print(
        f"recusa apos revogar: challenge_status={refused_challenge_status} "
        f"{safe_payload_summary(refused_challenge)}"
    )
    expect(
        refused_challenge_status == 401,
        f"challenge apos revogar status inesperado: {refused_challenge_status}",
    )

    print("resultado: todos os passos esperados foram confirmados")


def main():
    try:
        run()
    except Failure as exc:
        print(f"falha: {exc}", file=sys.stderr)
        return 1
    except Exception:
        print("falha: erro inesperado sem detalhes", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
