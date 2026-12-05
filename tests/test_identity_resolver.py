from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest

from elion.core.memory.identity_resolver import (
    resolve_telegram_identity,
)


def make_connection():
    connection = MagicMock()
    connection.__enter__.return_value = connection

    cursor = MagicMock()
    cursor.__enter__.return_value = cursor

    connection.cursor.return_value = cursor

    return connection, cursor


def test_resolves_telegram_identity():
    expected_user_id = uuid4()
    connection, cursor = make_connection()
    cursor.fetchone.return_value = (expected_user_id,)

    factory = Mock(return_value=connection)

    result = resolve_telegram_identity(
        "123456",
        connection_factory=factory,
    )

    assert result == expected_user_id
    assert isinstance(result, type(expected_user_id))

    cursor.execute.assert_called_once_with(
        "SELECT elion_private.resolve_telegram_identity(%s)",
        ("123456",),
    )


def test_returns_none_when_identity_does_not_exist():
    connection, cursor = make_connection()
    cursor.fetchone.return_value = (None,)

    result = resolve_telegram_identity(
        "123456",
        connection_factory=Mock(return_value=connection),
    )

    assert result is None


def test_returns_none_when_query_has_no_row():
    connection, cursor = make_connection()
    cursor.fetchone.return_value = None

    result = resolve_telegram_identity(
        "123456",
        connection_factory=Mock(return_value=connection),
    )

    assert result is None


@pytest.mark.parametrize(
    "external_id",
    ["", " ", "abc", "123abc", "-123", "123.45", "１２３"],
)
def test_rejects_invalid_external_id(external_id):
    factory = Mock()

    with pytest.raises(ValueError):
        resolve_telegram_identity(
            external_id,
            connection_factory=factory,
        )

    factory.assert_not_called()


def test_rejects_non_string_external_id():
    factory = Mock()

    with pytest.raises(TypeError):
        resolve_telegram_identity(
            123456,
            connection_factory=factory,
        )

    factory.assert_not_called()


def test_propagates_database_errors():
    connection, cursor = make_connection()
    cursor.execute.side_effect = RuntimeError("Falha simulada")

    factory = Mock(return_value=connection)

    with pytest.raises(RuntimeError, match="Falha simulada"):
        resolve_telegram_identity(
            "123456",
            connection_factory=factory,
        )
