import pytest

from elion.core.memory.postgres_client import create_postgres_connection


def test_database_url_missing(monkeypatch):
    monkeypatch.delenv("ELION_BACKEND_DATABASE_URL", raising=False)
    monkeypatch.setenv(
        "ELION_DATABASE_URL",
        "postgresql://admin:secret@localhost/admin",
    )

    with pytest.raises(ValueError, match="não foi configurada"):
        create_postgres_connection()


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/database",
        "postgres://localhost/database",
        "postgresql://user@localhost/database",
        "postgresql://user:password@localhost",
    ],
)
def test_invalid_database_url(monkeypatch, url):
    monkeypatch.setenv("ELION_BACKEND_DATABASE_URL", url)

    with pytest.raises(ValueError, match="formato inválido"):
        create_postgres_connection()


def test_create_postgres_connection(monkeypatch):
    from unittest.mock import Mock

    import elion.core.memory.postgres_client as postgres_client

    database_url = "postgresql://user:password@localhost/database"
    expected_connection = Mock()

    monkeypatch.setenv("ELION_BACKEND_DATABASE_URL", database_url)
    monkeypatch.setattr(
        postgres_client.psycopg,
        "connect",
        Mock(return_value=expected_connection),
    )

    connection = create_postgres_connection()

    assert connection is expected_connection
    postgres_client.psycopg.connect.assert_called_once_with(
        database_url,
        connect_timeout=10,
        sslmode="require",
    )
