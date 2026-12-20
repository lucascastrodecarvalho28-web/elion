import hashlib
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier
from uuid import uuid4

import pytest

from test_api_auth import pair_device

from elion.interfaces.api.auth_storage import AuthStorage
from elion.interfaces.api.pairing import PairingRegistry


@pytest.fixture
def path(tmp_path):
    return tmp_path / "auth.db"


def test_persiste_somente_hash_do_codigo(path):
    registry = PairingRegistry(AuthStorage(path), uuid4())
    code = registry.issue()
    raw = code.replace("-", "").encode("ascii")
    with closing(sqlite3.connect(path)) as db:
        digest, = db.execute("SELECT code_hash FROM pairing_codes").fetchone()
    assert digest == hashlib.sha256(raw).digest()
    assert code.encode() not in path.read_bytes()
    assert raw not in path.read_bytes()
    if os.name == "posix":
        assert path.stat().st_mode & 0o077 == 0


def test_consumo_simultaneo_com_conexoes_independentes(path):
    owner = uuid4()
    first = PairingRegistry(AuthStorage(path), owner)
    second = PairingRegistry(AuthStorage(path), owner)
    code = first.issue()
    barrier = Barrier(2, timeout=5)

    def attempt(registry):
        barrier.wait()
        return pair_device(registry, code)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(attempt, (first, second)))
    assert results.count(None) == 1
    assert first.list_devices() == [result for result in results if result is not None]


def test_falha_ao_inserir_aparelho_restaura_codigo(path):
    owner = uuid4()
    registry = PairingRegistry(AuthStorage(path), owner)
    code = registry.issue()
    with closing(sqlite3.connect(path)) as db:
        db.execute("""
            CREATE TRIGGER fail_insert BEFORE INSERT ON devices
            BEGIN SELECT RAISE(ABORT, 'falha simulada'); END
        """)
        with pytest.raises(sqlite3.IntegrityError, match="falha simulada"):
            pair_device(registry, code)
        assert registry.list_devices() == []
        db.execute("DROP TRIGGER fail_insert")
    reopened = PairingRegistry(AuthStorage(path), owner)
    assert pair_device(reopened, code).owner_id == owner
    assert pair_device(reopened, code) is None


def test_reinicio_preserva_tentativas_consumo_e_revogacao_individual(path):
    owner = uuid4()
    registry = PairingRegistry(AuthStorage(path, clock=lambda: 1000), owner)
    first = pair_device(registry, registry.issue())
    second_code = registry.issue()
    second = pair_device(registry, second_code)
    other = PairingRegistry(registry.storage, uuid4())
    assert not other.revoke(first.device_id)
    assert other.list_devices() == []
    assert registry.revoke(first.device_id)
    restarted = PairingRegistry(AuthStorage(path, clock=lambda: 1005), owner)
    assert pair_device(restarted, second_code) is None
    pending = restarted.issue()
    for _ in range(4):
        assert pair_device(restarted, "inválido") is None

    reopened = PairingRegistry(AuthStorage(path, clock=lambda: 1010), owner)
    assert pair_device(reopened, "inválido") is None
    assert pair_device(reopened, pending) is None
    assert not reopened.revoke(first.device_id)
    devices = {device.device_id: device for device in reopened.list_devices()}
    assert devices[first.device_id].revoked_at == 1000
    assert devices[second.device_id] == second
