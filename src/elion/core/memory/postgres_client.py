import os
from urllib.parse import urlparse

import psycopg
from psycopg import Connection


def create_postgres_connection() -> Connection:
    """Cria uma conexão operacional PostgreSQL com privilégios restritos."""

    database_url = os.getenv("ELION_BACKEND_DATABASE_URL", "").strip()

    if not database_url:
        raise ValueError(
            "A variável ELION_BACKEND_DATABASE_URL não foi configurada."
        )

    parsed_url = urlparse(database_url)

    if (
        parsed_url.scheme not in ("postgres", "postgresql")
        or not parsed_url.hostname
        or not parsed_url.username
        or not parsed_url.password
        or not parsed_url.path.strip("/")
    ):
        raise ValueError(
            "ELION_BACKEND_DATABASE_URL possui formato inválido."
        )

    return psycopg.connect(
        database_url,
        connect_timeout=10,
        sslmode="require",
    )


def create_memory_backend_connection() -> Connection:
    """Cria uma conexão exclusiva para operações do backend de memória."""

    database_url = os.getenv("ELION_MEMORY_DATABASE_URL", "").strip()

    if not database_url:
        raise ValueError(
            "A variável ELION_MEMORY_DATABASE_URL não foi configurada."
        )

    parsed_url = urlparse(database_url)

    if (
        parsed_url.scheme not in ("postgres", "postgresql")
        or not parsed_url.hostname
        or not parsed_url.username
        or not parsed_url.password
        or not parsed_url.path.strip("/")
    ):
        raise ValueError(
            "ELION_MEMORY_DATABASE_URL possui formato inválido."
        )

    return psycopg.connect(
        database_url,
        connect_timeout=10,
        sslmode="require",
    )
