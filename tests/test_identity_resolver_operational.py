import os
from urllib.parse import urlsplit, urlunsplit
from uuid import uuid4

import psycopg
import pytest

from elion.core.memory.identity_resolver import resolve_telegram_identity
from elion.core.memory.postgres_client import create_postgres_connection


def test_identity_resolver_operational_role_and_tls(monkeypatch):
    backend_url = os.getenv("ELION_BACKEND_DATABASE_URL")
    admin_url = os.getenv("ELION_OPERATIONAL_TEST_ADMIN_URL")

    if not backend_url:
        pytest.skip("ELION_BACKEND_DATABASE_URL não configurada.")

    if not admin_url:
        pytest.skip("ELION_OPERATIONAL_TEST_ADMIN_URL não configurada.")

    test_database = os.getenv(
        "ELION_LAB_IDENTITY_DATABASE",
        "elion_identity_resolver_replay",
    )
    app_role = os.getenv(
        "ELION_LAB_IDENTITY_APP_ROLE",
        "elion_app_login_probe",
    )
    admin_role = os.getenv(
        "ELION_LAB_IDENTITY_ADMIN_ROLE",
        "elion_admin",
    )

    backend_parts = urlsplit(backend_url)
    admin_parts = urlsplit(admin_url)

    assert backend_parts.hostname == admin_parts.hostname
    assert backend_parts.port == admin_parts.port

    assert backend_parts.username == app_role
    assert admin_parts.username == admin_role

    # Direciona ambas as conexões exclusivamente para o banco de replay.
    test_backend_url = urlunsplit(
        backend_parts._replace(path=f"/{test_database}")
    )
    test_admin_url = urlunsplit(
        admin_parts._replace(path=f"/{test_database}")
    )

    monkeypatch.setenv(
        "ELION_BACKEND_DATABASE_URL",
        test_backend_url,
    )

    user_id = uuid4()
    external_id = str(uuid4().int)
    missing_external_id = str(uuid4().int)

    prepared = False

    try:
        # Preparação administrativa dos registros fictícios.
        with psycopg.connect(test_admin_url) as admin:
            prepared = True

            admin.execute(
                """
                INSERT INTO elion.elion_users (user_id)
                VALUES (%s)
                """,
                (user_id,),
            )

            admin.execute(
                """
                INSERT INTO elion.user_identities
                    (user_id, provider, external_id)
                VALUES (%s, 'telegram', %s)
                """,
                (user_id, external_id),
            )

        # Confirma identidade operacional e TLS.
        with create_postgres_connection() as connection:
            identity = connection.execute(
                """
                SELECT current_user, session_user, current_database()
                """
            ).fetchone()

            assert identity == (
                app_role,
                app_role,
                test_database,
            )

            ssl_enabled = connection.execute(
                """
                SELECT ssl
                FROM pg_stat_ssl
                WHERE pid = pg_backend_pid()
                """
            ).fetchone()[0]

            assert ssl_enabled is True

        # Resolução pelo caminho autorizado.
        assert resolve_telegram_identity(external_id) == user_id

        # Identidade inexistente deve retornar None.
        assert resolve_telegram_identity(missing_external_id) is None

        # O backend não deve consultar diretamente a tabela protegida.
        with create_postgres_connection() as connection:
            with pytest.raises(psycopg.errors.InsufficientPrivilege):
                connection.execute(
                    """
                    SELECT user_id, provider, external_id
                    FROM elion.user_identities
                    """
                ).fetchall()

    finally:
        if prepared:
            # Limpeza administrativa dos registros deste teste.
            with psycopg.connect(test_admin_url) as admin:
                admin.execute(
                    """
                    DELETE FROM elion.user_identities
                    WHERE provider = 'telegram'
                      AND external_id = %s
                    """,
                    (external_id,),
                )

                admin.execute(
                    """
                    DELETE FROM elion.elion_users
                    WHERE user_id = %s
                    """,
                    (user_id,),
                )
