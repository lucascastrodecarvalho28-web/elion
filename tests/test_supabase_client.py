from unittest.mock import patch

import pytest

from elion.core.memory.supabase_client import create_supabase_client


def test_rejects_missing_supabase_url(monkeypatch):
    monkeypatch.delenv("SUPABASE_URL", raising=False)
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "fake-secret")

    with pytest.raises(ValueError, match="SUPABASE_URL"):
        create_supabase_client()


def test_rejects_blank_supabase_url(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "   ")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "fake-secret")

    with pytest.raises(ValueError, match="SUPABASE_URL"):
        create_supabase_client()


def test_rejects_invalid_supabase_url(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "http://example.com")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "fake-secret")

    with pytest.raises(ValueError, match="formato inválido"):
        create_supabase_client()


def test_rejects_missing_secret_key(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.delenv("SUPABASE_SECRET_KEY", raising=False)

    with pytest.raises(ValueError, match="SUPABASE_SECRET_KEY"):
        create_supabase_client()


def test_rejects_blank_secret_key(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "   ")

    with pytest.raises(ValueError, match="SUPABASE_SECRET_KEY"):
        create_supabase_client()


def test_creates_client_with_environment_credentials(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.supabase.co")
    monkeypatch.setenv("SUPABASE_SECRET_KEY", "fake-secret")

    with patch(
        "elion.core.memory.supabase_client.create_client"
    ) as mocked_create:
        create_supabase_client()

    mocked_create.assert_called_once_with(
        "https://example.supabase.co",
        "fake-secret",
    )
