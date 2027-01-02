import os
import sqlite3
from datetime import datetime
from pathlib import Path
from threading import RLock

from elion.core.conversation.models import (
    ConversationMessage,
    ConversationSession,
)
from elion.core.conversation.storage import ConversationStorage


def _ensure_private_database_file(path: Path) -> None:
    if os.name == "nt":
        return

    flags = os.O_CREAT | os.O_WRONLY
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    descriptor = os.open(path, flags, 0o600)

    try:
        os.fchmod(descriptor, 0o600)
    finally:
        os.close(descriptor)


class SQLiteConversationStorage(ConversationStorage):
    """Armazena sessões e mensagens persistentemente em SQLite."""

    def __init__(self, database_path: str = "data/elion_memory.db"):
        self.database_path = str(database_path)
        self._lock = RLock()

        if self.database_path not in {":memory:", ""}:
            database_file = Path(self.database_path)
            database_file.parent.mkdir(
                parents=True,
                exist_ok=True,
            )
            _ensure_private_database_file(database_file)

        self._connection = sqlite3.connect(
            self.database_path,
            check_same_thread=False,
            timeout=30.0,
        )
        self._connection.row_factory = sqlite3.Row
        self._closed = False

        self._connection.execute("PRAGMA foreign_keys = ON")
        self._connection.execute("PRAGMA busy_timeout = 30000")
        self._connection.execute("PRAGMA journal_mode = WAL")
        self._connection.execute("PRAGMA synchronous = FULL")

        self._initialize_database()

    def _initialize_database(self) -> None:
        with self._lock, self._connection:
            self._connection.executescript("""
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    user_id TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id TEXT NOT NULL,
                    position INTEGER NOT NULL,
                    role TEXT NOT NULL CHECK (
                        role IN ('user', 'assistant')
                    ),
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id)
                        REFERENCES sessions(session_id)
                        ON DELETE CASCADE,
                    UNIQUE(session_id, position)
                );

                CREATE TABLE IF NOT EXISTS main_sessions (
                    user_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    FOREIGN KEY (session_id)
                        REFERENCES sessions(session_id)
                        ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_sessions_user
                    ON sessions(user_id);

                CREATE INDEX IF NOT EXISTS idx_messages_session
                    ON messages(session_id, position);
            """)

    def save_session(self, session: ConversationSession) -> None:
        if not isinstance(session, ConversationSession):
            raise TypeError("session precisa ser ConversationSession.")

        with self._lock, self._connection:
            existing = self._connection.execute(
                """
                SELECT user_id
                FROM sessions
                WHERE session_id = ?
                """,
                (session.session_id,),
            ).fetchone()

            if existing is not None and existing["user_id"] != session.user_id:
                raise ValueError(
                    "A sessão já pertence a outro usuário."
                )

            self._connection.execute(
                """
                INSERT INTO sessions (session_id, user_id, created_at)
                VALUES (?, ?, ?)
                ON CONFLICT(session_id) DO UPDATE SET
                    created_at = excluded.created_at
                """,
                (
                    session.session_id,
                    session.user_id,
                    session.created_at.isoformat(),
                ),
            )

            self._connection.execute(
                "DELETE FROM messages WHERE session_id = ?",
                (session.session_id,),
            )

            self._connection.executemany(
                """
                INSERT INTO messages (
                    session_id,
                    position,
                    role,
                    content,
                    created_at
                )
                VALUES (?, ?, ?, ?, ?)
                """,
                [
                    (
                        session.session_id,
                        position,
                        message.role,
                        message.content,
                        message.created_at.isoformat(),
                    )
                    for position, message in enumerate(session.messages)
                ],
            )

    def get_session(self, session_id: str) -> ConversationSession | None:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT session_id, user_id, created_at
                FROM sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

            if row is None:
                return None

            message_rows = self._connection.execute(
                """
                SELECT role, content, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY position
                """,
                (session_id,),
            ).fetchall()

        session = ConversationSession(
            user_id=row["user_id"],
            session_id=row["session_id"],
            created_at=datetime.fromisoformat(row["created_at"]),
        )

        for message_row in message_rows:
            session.add_message(
                ConversationMessage(
                    role=message_row["role"],
                    content=message_row["content"],
                    created_at=datetime.fromisoformat(
                        message_row["created_at"]
                    ),
                )
            )

        return session

    def get_main_session_id(self, user_id: str) -> str | None:
        with self._lock:
            row = self._connection.execute(
                """
                SELECT session_id
                FROM main_sessions
                WHERE user_id = ?
                """,
                (user_id,),
            ).fetchone()

            return row["session_id"] if row else None

    def set_main_session_id(
        self,
        user_id: str,
        session_id: str,
    ) -> None:
        with self._lock, self._connection:
            session = self._connection.execute(
                """
                SELECT user_id
                FROM sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()

            if session is None or session["user_id"] != user_id:
                raise ValueError(
                    "A sessão não pertence ao usuário informado."
                )

            self._connection.execute(
                """
                INSERT INTO main_sessions (user_id, session_id)
                VALUES (?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    session_id = excluded.session_id
                """,
                (user_id, session_id),
            )

    def delete_session(self, session_id: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM sessions WHERE session_id = ?",
                (session_id,),
            )
            return cursor.rowcount > 0

    def delete_user(self, user_id: str) -> bool:
        with self._lock, self._connection:
            cursor = self._connection.execute(
                "DELETE FROM sessions WHERE user_id = ?",
                (user_id,),
            )
            return cursor.rowcount > 0

    def close(self) -> None:
        """Fecha a conexão com segurança. Chamadas repetidas são permitidas."""
        with self._lock:
            if self._closed:
                return

            self._connection.close()
            self._closed = True
