"""Cadastro local de aparelhos, separado do histórico de conversas."""

import os
import secrets
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import time
from uuid import UUID, uuid4


@dataclass(frozen=True)
class Device:
    device_id: UUID
    owner_id: UUID
    created_at: float
    revoked_at: float | None = None


class AuthStorage:
    def __init__(
        self,
        path: Path = Path("data/elion_auth.db"),
        *,
        clock: Callable[[], float] = time,
    ):
        self.path = Path(path)
        self.clock = clock
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
        with os.fdopen(os.open(self.path, flags, 0o600), "r+b") as file:
            if os.name == "posix":
                os.fchmod(file.fileno(), 0o600)

        with self._transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS pairing_codes (
                    owner_id TEXT PRIMARY KEY NOT NULL,
                    code_hash BLOB NOT NULL,
                    expires_at REAL NOT NULL,
                    attempts_left INTEGER NOT NULL CHECK (attempts_left >= 0)
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS devices (
                    device_id TEXT PRIMARY KEY NOT NULL,
                    owner_id TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    revoked_at REAL
                )
            """)

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        # Reserve a escrita antes de consultar validade, tentativas ou consumo.
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            yield db

    def replace_code(self, owner: UUID, digest: bytes, ttl: int, attempts: int) -> None:
        with self._transaction() as db:
            db.execute(
                """INSERT OR REPLACE INTO pairing_codes
                   (owner_id, code_hash, expires_at, attempts_left)
                   VALUES (?, ?, ?, ?)""",
                (str(owner), digest, self.clock() + ttl, attempts),
            )

    def consume_code(self, owner: UUID, digest: bytes | None) -> Device | None:
        with self._transaction() as db:
            now = self.clock()
            row = db.execute(
                """SELECT code_hash FROM pairing_codes
                   WHERE owner_id = ? AND expires_at > ? AND attempts_left > 0""",
                (str(owner), now),
            ).fetchone()
            if row is None:
                return None
            if digest is None or not secrets.compare_digest(row[0], digest):
                db.execute(
                    """UPDATE pairing_codes SET attempts_left = attempts_left - 1
                       WHERE owner_id = ?""",
                    (str(owner),),
                )
                # A tentativa inválida precisa ser confirmada na transação.
                return None

            db.execute("DELETE FROM pairing_codes WHERE owner_id = ?", (str(owner),))
            device = Device(uuid4(), owner, now)
            db.execute(
                "INSERT INTO devices (device_id, owner_id, created_at) VALUES (?, ?, ?)",
                (str(device.device_id), str(owner), now),
            )
            return device

    def list_devices(self, owner: UUID) -> list[Device]:
        with closing(sqlite3.connect(self.path)) as db:
            rows = db.execute(
                """SELECT device_id, created_at, revoked_at FROM devices
                   WHERE owner_id = ? ORDER BY created_at, device_id""",
                (str(owner),),
            )
            return [
                Device(UUID(device_id), owner, created, revoked)
                for device_id, created, revoked in rows
            ]

    def revoke(self, owner: UUID, device_id: UUID) -> bool:
        with self._transaction() as db:
            result = db.execute(
                """UPDATE devices SET revoked_at = ?
                   WHERE owner_id = ? AND device_id = ? AND revoked_at IS NULL""",
                (self.clock(), str(owner), str(device_id)),
            )
            return result.rowcount == 1
