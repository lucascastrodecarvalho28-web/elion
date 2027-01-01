import asyncio
import hashlib
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

from elion.core.assistant import ElionAssistant
from elion.core.execution.metadata import AssistantResult
from elion.interfaces.api import auth
from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry
from elion.interfaces.telegram import TelegramInterface


def generate_key():
    return ec.generate_private_key(ec.SECP256R1())


def public_bytes(key):
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def sign(key, challenge, purpose="authenticate", method="POST", path="/auth/check", body=b""):
    # Cliente independente para validar a serialização do protocolo.
    fields = [
        "elion-v1", str(challenge.device_id), challenge.nonce.hex(),
        purpose, method, path, hashlib.sha256(body).hexdigest(),
    ]
    message = json.dumps(fields, separators=(",", ":"), ensure_ascii=False).encode()
    return key.sign(message, ec.ECDSA(hashes.SHA256()))


def pair_device(registry, code, key=None):
    key = key or generate_key()
    public = public_bytes(key)
    challenge = registry.challenge(public)
    proof = sign(key, challenge, "pair", path="/auth/pair", body=code.encode())
    return registry.pair(code, public, challenge, proof)


@pytest.fixture
def registry(tmp_path):
    return PairingRegistry(AuthStorage(tmp_path / "auth.db", clock=Mock(return_value=1000)), uuid4())


@pytest.fixture
def request_proof(registry):
    key = generate_key()
    device = pair_device(registry, registry.issue(), key)
    challenge = registry.storage.authentication_challenge(device.device_id)
    assert len(challenge.nonce) == 32
    return dict(
        storage=registry.storage, challenge=challenge, signature=sign(key, challenge),
        method="POST", path="/auth/check", body=b"",
    )


def test_identidade_equivalente_ao_telegram_e_uso_unico(registry, request_proof):
    registry.storage.clock.return_value += 59.99
    identity = auth.authenticate(**request_proof)
    assert identity.owner_id == registry.owner_id
    assert auth.authenticate(**request_proof) is None

    assistant = Mock(spec=ElionAssistant)
    assistant.process_message_result.return_value = AssistantResult(
        "ok", used_memory_ids=()
    )
    resolver = Mock(return_value=registry.owner_id)
    interface = TelegramInterface(assistant, frozenset({123}), identity_resolver=resolver)
    update = SimpleNamespace(
        effective_message=SimpleNamespace(text="Olá", reply_text=AsyncMock()),
        effective_chat=SimpleNamespace(type="private"), effective_user=SimpleNamespace(id=123),
    )
    asyncio.run(interface.handle_message(update, None))
    resolver.assert_called_once_with("123")
    assistant.process_message_result.assert_called_once_with(
        "Olá", user_id=identity.user_id, owner_id=identity.owner_id
    )
    assert not hasattr(identity, "session_id")


@pytest.mark.parametrize("change", [
    {"method": "GET"}, {"path": "/outra"}, {"body": b"alterado"}, {"signature": b"invalid!"},
])
def test_recusa_adulteracao(request_proof, change):
    assert auth.authenticate(**(request_proof | change)) is None


def test_outro_aparelho_e_finalidade_incorreta(registry, request_proof):
    key = generate_key()
    other = pair_device(registry, registry.issue(), key)
    challenge = request_proof["challenge"]
    request_proof["signature"] = sign(key, challenge)
    assert auth.authenticate(**request_proof) is None
    swapped = replace(challenge, device_id=other.device_id)
    request_proof.update(challenge=swapped, signature=sign(key, swapped))
    assert auth.authenticate(**request_proof) is None
    fresh = registry.storage.authentication_challenge(other.device_id)
    request_proof.update(challenge=fresh, signature=sign(key, fresh, "pair"))
    assert auth.authenticate(**request_proof) is None


@pytest.mark.parametrize("elapsed", [60, 61])
def test_expiracao_de_ambos_os_desafios(registry, request_proof, elapsed):
    key = generate_key()
    public = public_bytes(key)
    code = registry.issue()
    challenge = registry.challenge(public)
    signature = sign(key, challenge, "pair", path="/auth/pair", body=code.encode())
    registry.storage.clock.return_value += elapsed
    assert auth.authenticate(**request_proof) is None
    assert registry.pair(code, public, challenge, signature) is None


def test_revogacao_entre_assinatura_e_consumo(registry, request_proof, monkeypatch):
    verify = auth.verify
    device_id = request_proof["challenge"].device_id

    def revoke_after_verify(*args):
        assert verify(*args)
        assert registry.revoke(device_id)
        return True

    monkeypatch.setattr(auth, "verify", revoke_after_verify)
    assert auth.authenticate(**request_proof) is None
    assert registry.storage.authentication_challenge(device_id) is None


def test_autenticacao_concorrente(request_proof):
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: auth.authenticate(**request_proof), range(2)))
    assert results.count(None) == 1


def test_registro_exige_chave_original_e_prova_sem_expor_codigo(registry, caplog, capsys):
    code = registry.issue()
    key = generate_key()
    other = generate_key()
    public = public_bytes(key)
    assert registry.challenge(b"malformada") is None
    assert registry.challenge(bytes([4]) + bytes(64)) is None
    challenge = registry.challenge(public)
    wrong = sign(other, challenge, "pair", path="/auth/pair", body=code.encode())
    assert registry.pair(code, public, challenge, wrong) is None
    assert registry.pair(code, public_bytes(other), challenge, wrong) is None
    assert registry.list_devices() == []
    signature = sign(key, challenge, "pair", path="/auth/pair", body=code.encode())
    device = registry.pair(code, public, challenge, signature)
    assert registry.storage.active_key(device.device_id) == public
    assert code not in repr(device) + caplog.text + str(capsys.readouterr())
    assert signature.hex() not in caplog.text


def test_desafio_de_registro_consumido_mesmo_com_codigo_errado(registry):
    code = registry.issue()
    key = generate_key()
    public = public_bytes(key)
    challenge = registry.challenge(public)
    for attempt in ("errado", code):
        signature = sign(key, challenge, "pair", path="/auth/pair", body=attempt.encode())
        assert registry.pair(attempt, public, challenge, signature) is None
    assert registry.list_devices() == []


def test_migracao_preserva_cadastro_antigo_sem_autenticar(tmp_path):
    path = tmp_path / "old.db"
    owner, device = uuid4(), uuid4()
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE devices (device_id TEXT PRIMARY KEY, owner_id TEXT,
                    created_at REAL, revoked_at REAL)""")
        db.execute("INSERT INTO devices VALUES (?, ?, 1, NULL)", (str(device), str(owner)))
    storage = AuthStorage(path)
    assert storage.list_devices(owner)[0].device_id == device
    assert storage.authentication_challenge(device) is None
    assert storage.revoke(owner, device)


def test_entrada_malformada_recusada_sem_eco(request_proof, capsys, caplog):
    marker = "material-ficticio"
    challenge = request_proof["challenge"]
    for change in (
        {"challenge": replace(challenge, nonce=marker.encode())},
        {"path": marker + chr(0xD800)},
        {"signature": marker.encode()},
    ):
        assert auth.authenticate(**(request_proof | change)) is None
    assert marker not in caplog.text + str(capsys.readouterr())


def test_chave_publica_persistida_autentica_apos_reinicio(registry):
    key = generate_key()
    device = pair_device(registry, registry.issue(), key)
    storage = AuthStorage(registry.storage.path)
    assert storage.active_key(device.device_id) == public_bytes(key)
    challenge = storage.authentication_challenge(device.device_id)
    identity = auth.authenticate(
        storage, challenge, sign(key, challenge), method="POST", path="/auth/check", body=b""
    )
    assert identity.owner_id == registry.owner_id
