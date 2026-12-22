"""Teste operacional ignorado por padrão: ponte Android A.6 local.

Só roda quando ELION_A6_SERVER_URL está definida e o servidor local com
provedor simulado está no ar na porta 8000. Não acessa serviço real. O código
de pareamento é passado por variável de ambiente apenas para o aparelho de teste
deste teste; o script de linha de comando usa getpass, nunca argumento.

O teste de ciclo de vida sobe o servidor local em pasta temporária, revoga o
aparelho de teste, confirma a recusa depois da revogação, encerra o servidor,
confirma que a porta fechou e apaga a pasta temporária. A evidência impressa
contém apenas campos seguros, nunca o código de pareamento.
"""

import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

BASE_URL = os.getenv("ELION_A6_SERVER_URL")
ROOT = Path(__file__).resolve().parents[1]

pytestmark = pytest.mark.skipif(
    not BASE_URL,
    reason="ELION_A6_SERVER_URL não configurada.",
)


def post(path, body, headers=None):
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


def wait_port_closed(port, timeout=15.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.settimeout(0.5)
            if sock.connect_ex(("127.0.0.1", port)) != 0:
                return True
        time.sleep(0.2)
    return False


def wait_health(url, timeout=20.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url + "/health", timeout=2) as response:
                if response.status == 200:
                    return True
        except (urllib.error.URLError, OSError):
            time.sleep(0.2)
    return False


def test_ciclo_de_vida_sanitizado_revogacao_recusa_porta_e_bancos():
    parsed = urlparse(BASE_URL)
    if (parsed.hostname, parsed.port) != ("127.0.0.1", 8000):
        pytest.skip("O ciclo de vida usa o servidor local em 127.0.0.1:8000.")
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.5)
        if sock.connect_ex(("127.0.0.1", 8000)) == 0:
            pytest.skip("Porta 8000 em uso; o ciclo de vida sobe o próprio servidor.")

    tmp_dir = Path(tempfile.mkdtemp(prefix="elion_a6_"))
    server = None
    tmp_removed = False
    try:
        env = os.environ.copy()
        for name in (
            "ELION_MEMORY_DATABASE_URL",
            "ELION_BACKEND_DATABASE_URL",
            "ELION_OPERATIONAL_TEST_ADMIN_URL",
        ):
            env.pop(name, None)
        env["ELION_PAIRING_OWNER_ID"] = str(uuid4())
        env["ELION_DATABASE_PATH"] = str(tmp_dir / "conversations.db")
        env["PYTHONPATH"] = str(ROOT / "src")

        server = subprocess.Popen(
            [sys.executable, str(ROOT / "main_server.py")],
            cwd=tmp_dir,
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        assert wait_health(BASE_URL), "servidor local não respondeu ao health"

        issued = subprocess.run(
            [
                sys.executable,
                "-c",
                (
                    f"import sys; sys.path.insert(0, {str(ROOT)!r}); "
                    "import main_pairing; sys.stdout.isatty = lambda: True; "
                    "raise SystemExit(main_pairing.main(['issue']))"
                ),
            ],
            cwd=tmp_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert issued.returncode == 0, "emissão do código falhou"
        code = issued.stdout.strip()
        assert code, "código de pareamento vazio"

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
        body = code.encode("utf-8")
        message = signed_message(device_id, result["challenge"], "pair", "POST", "/auth/pair", body)
        signature = key.sign(message, ec.ECDSA(hashes.SHA256())).hex()
        status, paired = post(
            "/auth/pair",
            body,
            {
                "X-Elion-Device-Id": device_id,
                "X-Elion-Challenge": result["challenge"],
                "X-Elion-Signature": signature,
                "X-Elion-Public-Key": public,
            },
        )
        assert status == 201
        assert paired.get("paired") is True

        # Desafio emitido antes da revogação para provar a recusa depois dela.
        pending_body = json.dumps(
            {"request_id": str(uuid4()), "message": "Olá após revogar"},
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        status, pending = post(
            "/auth/challenge",
            json.dumps({"purpose": "authenticate", "device_id": device_id}, separators=(",", ":")).encode(),
        )
        assert status == 200
        pending_message = signed_message(
            device_id, pending["challenge"], "authenticate", "POST", "/chat", pending_body
        )
        pending_headers = {
            "X-Elion-Device-Id": device_id,
            "X-Elion-Challenge": pending["challenge"],
            "X-Elion-Signature": key.sign(pending_message, ec.ECDSA(hashes.SHA256())).hex(),
        }

        revoked = subprocess.run(
            [sys.executable, str(ROOT / "main_pairing.py"), "revoke", device_id],
            cwd=tmp_dir,
            env=env,
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert revoked.returncode == 0

        refused_chat, _ = post("/chat", pending_body, pending_headers)
        refused_challenge, _ = post(
            "/auth/challenge",
            json.dumps({"purpose": "authenticate", "device_id": device_id}, separators=(",", ":")).encode(),
        )
        assert refused_chat == 401
        assert refused_challenge == 401

        server.terminate()
        server.wait(timeout=15)
        server = None
        port_closed = wait_port_closed(8000)
        assert port_closed

        shutil.rmtree(tmp_dir)
        tmp_removed = not tmp_dir.exists()
        assert tmp_removed

        evidence = (
            f"evidencia: revoke_exit={revoked.returncode} recusa_chat={refused_chat} "
            f"recusa_challenge={refused_challenge} porta_fechada={port_closed} "
            f"bancos_removidos={tmp_removed}"
        )
        assert code not in evidence
        print(evidence)
    finally:
        if server is not None:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)
        if tmp_dir.exists():
            shutil.rmtree(tmp_dir, ignore_errors=True)
