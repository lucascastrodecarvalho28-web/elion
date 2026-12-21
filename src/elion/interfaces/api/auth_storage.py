"""Cadastro local de aparelhos, separado do histórico de conversas."""

import os
import secrets
import sqlite3
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from time import time
from uuid import UUID, uuid4


IDEMPOTENCY_TTL = 86400
IDEMPOTENCY_IN_PROGRESS_TTL = 120


@dataclass(frozen=True)
class Device:
    device_id: UUID
    owner_id: UUID
    created_at: float
    revoked_at: float | None = None


@dataclass(frozen=True)
class Challenge:
    device_id: UUID
    nonce: bytes


class AuthStorage:
    def __init__(
        self,
        path: Path = Path("data/elion_auth.db"),
        *,
        clock: Callable[[], float] = time,
    ):
        self.path = Path(path)
        self.clock = clock
        # Reservas ativas neste processo. Após reinício o mapa nasce vazio.
        self._active_lock = Lock()
        self._active: dict[tuple[str, str], str] = {}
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

            # Os cadastros da A.3.1 permanecem sem chave até novo pareamento.
            columns = {row[1] for row in db.execute("PRAGMA table_info(devices)")}
            if "public_key" not in columns:
                db.execute("ALTER TABLE devices ADD COLUMN public_key BLOB")
            db.execute("""
                CREATE TABLE IF NOT EXISTS auth_challenges (
                    nonce BLOB PRIMARY KEY NOT NULL,
                    device_id TEXT NOT NULL,
                    owner_id TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    public_key BLOB NOT NULL,
                    expires_at REAL NOT NULL
                )
            """)
            db.execute("""
                CREATE TABLE IF NOT EXISTS chat_idempotency (
                    owner_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    body_hash BLOB NOT NULL,
                    status TEXT NOT NULL,
                    http_status INTEGER,
                    response_text TEXT,
                    reservation TEXT,
                    expires_at REAL NOT NULL,
                    PRIMARY KEY (owner_id, request_id)
                )
            """)
            columns = {row[1] for row in db.execute("PRAGMA table_info(chat_idempotency)")}
            if "reservation" not in columns:
                db.execute("ALTER TABLE chat_idempotency ADD COLUMN reservation TEXT")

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

    def _issue(self, db, owner: UUID, device_id: UUID, purpose: str, key: bytes) -> Challenge:
        now = self.clock()
        db.execute("DELETE FROM auth_challenges WHERE expires_at <= ?", (now,))
        challenge = Challenge(device_id, secrets.token_bytes(32))
        db.execute(
            """INSERT INTO auth_challenges
               (nonce, device_id, owner_id, purpose, public_key, expires_at)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (challenge.nonce, str(device_id), str(owner), purpose, key, now + 60),
        )
        return challenge

    def registration_challenge(self, owner: UUID, key: bytes) -> Challenge:
        with self._transaction() as db:
            return self._issue(db, owner, uuid4(), "pair", key)

    def authentication_challenge(self, device_id: UUID) -> Challenge | None:
        with self._transaction() as db:
            row = db.execute(
                """SELECT owner_id, public_key FROM devices WHERE device_id = ?
                   AND revoked_at IS NULL AND public_key IS NOT NULL""",
                (str(device_id),),
            ).fetchone()
            if row is None:
                return None
            return self._issue(db, UUID(row[0]), device_id, "authenticate", row[1])

    def active_key(self, device_id: UUID) -> bytes | None:
        with closing(sqlite3.connect(self.path)) as db:
            row = db.execute(
                "SELECT public_key FROM devices WHERE device_id = ? AND revoked_at IS NULL",
                (str(device_id),),
            ).fetchone()
            return row[0] if row else None

    def _consume_challenge(self, db, challenge: Challenge, purpose: str, key: bytes) -> UUID | None:
        row = db.execute(
            """DELETE FROM auth_challenges WHERE nonce = ? AND device_id = ?
               AND purpose = ? AND public_key = ? AND expires_at > ?
               RETURNING owner_id""",
            (challenge.nonce, str(challenge.device_id), purpose, key, self.clock()),
        ).fetchone()
        return UUID(row[0]) if row else None

    def finish_authentication(self, challenge: Challenge, key: bytes) -> UUID | None:
        with self._transaction() as db:
            owner = self._consume_challenge(db, challenge, "authenticate", key)
            if owner is None:
                return None
            # A revogação pode ocorrer durante a verificação da assinatura.
            active = db.execute(
                """SELECT 1 FROM devices WHERE device_id = ? AND owner_id = ?
                   AND public_key = ? AND revoked_at IS NULL""",
                (str(challenge.device_id), str(owner), key),
            ).fetchone()
            return owner if active else None

    def finish_registration(
        self, owner: UUID, digest: bytes | None, challenge: Challenge, key: bytes
    ) -> Device | None:
        with self._transaction() as db:
            if self._consume_challenge(db, challenge, "pair", key) != owner:
                return None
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
            device = Device(challenge.device_id, owner, now)
            db.execute(
                "INSERT INTO devices (device_id, owner_id, created_at, public_key) VALUES (?, ?, ?, ?)",
                (str(device.device_id), str(owner), now, key),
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
            if result.rowcount:
                db.execute("DELETE FROM auth_challenges WHERE device_id = ?", (str(device_id),))
            return result.rowcount == 1

    def reserve_chat(
        self,
        owner: UUID,
        request_id: UUID,
        body_hash: bytes,
        *,
        reservation: str | None = None,
    ) -> tuple[str, int | None, str | None]:
        key = (str(owner), str(request_id))
        with self._active_lock, self._transaction() as db:
            now = self.clock()
            # Só resultados concluídos expiram. Reserva em andamento ou de
            # resultado desconhecido nunca é apagada por tempo.
            db.execute(
                "DELETE FROM chat_idempotency WHERE status = 'done' AND expires_at <= ?",
                (now,),
            )
            row = db.execute(
                """SELECT body_hash, status, http_status, response_text, reservation
                   FROM chat_idempotency WHERE owner_id = ? AND request_id = ?""",
                key,
            ).fetchone()
            if row is None:
                token = reservation or secrets.token_hex(16)
                db.execute(
                    """INSERT INTO chat_idempotency
                       (owner_id, request_id, body_hash, status, reservation, expires_at)
                       VALUES (?, ?, ?, 'in_progress', ?, ?)""",
                    (key[0], key[1], body_hash, token, now + IDEMPOTENCY_IN_PROGRESS_TTL),
                )
                self._active[key] = token
                return ("reserved", None, None)
            if row[1] == "in_progress":
                if row[4] is not None and self._active.get(key) == row[4]:
                    return ("conflict", None, None)
                # A execução dona não está mais ativa (processo caiu antes de
                # finalizar). O resultado é desconhecido: vira estado terminal,
                # sem expirar e sem reexecutar o turno.
                db.execute(
                    """UPDATE chat_idempotency SET status = 'unknown'
                       WHERE owner_id = ? AND request_id = ?
                       AND status = 'in_progress' AND reservation IS ?""",
                    (key[0], key[1], row[4]),
                )
                return ("conflict", None, None)
            if row[1] != "done" or row[0] != body_hash:
                return ("conflict", None, None)
            return ("replay", row[2], row[3])

    def finish_chat(
        self,
        owner: UUID,
        request_id: UUID,
        http_status: int,
        response_text: str | None,
        *,
        reservation: str | None = None,
    ) -> None:
        key = (str(owner), str(request_id))
        with self._active_lock:
            token = reservation if reservation is not None else self._active.get(key)
            if token is None:
                return
            with self._transaction() as db:
                db.execute(
                    """UPDATE chat_idempotency
                       SET status = 'done', http_status = ?, response_text = ?, expires_at = ?
                       WHERE owner_id = ? AND request_id = ? AND status = 'in_progress'
                       AND reservation = ?""",
                    (http_status, response_text, self.clock() + IDEMPOTENCY_TTL, key[0], key[1], token),
                )
            if self._active.get(key) == token:
                self._active.pop(key, None)

    def release_chat(
        self, owner: UUID, request_id: UUID, *, reservation: str | None = None
    ) -> None:
        key = (str(owner), str(request_id))
        with self._active_lock:
            token = reservation if reservation is not None else self._active.get(key)
            if token is None:
                return
            with self._transaction() as db:
                db.execute(
                    """DELETE FROM chat_idempotency
                       WHERE owner_id = ? AND request_id = ? AND status = 'in_progress'
                       AND reservation = ?""",
                    (key[0], key[1], token),
                )
            if self._active.get(key) == token:
                self._active.pop(key, None)
