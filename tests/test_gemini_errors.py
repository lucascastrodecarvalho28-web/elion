from types import SimpleNamespace
from unittest.mock import Mock

import pytest
import httpx
from google.genai import errors as genai_errors

from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderRateLimitError,
    ProviderResponseError,
    ProviderTimeoutError,
)
from elion.core.providers.gemini import GeminiAIProvider


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    return GeminiAIProvider()


@pytest.mark.parametrize(
    "status, expected_error",
    [
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (408, ProviderTimeoutError),
        (504, ProviderTimeoutError),
        (429, ProviderRateLimitError),
        (500, ProviderConnectionError),
        (503, ProviderConnectionError),
        (400, ProviderResponseError),
    ],
)
def test_gemini_classifica_erros_http(provider, status, expected_error):
    error = genai_errors.APIError(
        status,
        {"error": {"message": "Erro simulado"}},
    )

    provider.client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=Mock(side_effect=error)
        )
    )

    with pytest.raises(expected_error):
        provider.generate_response("Teste")


@pytest.mark.parametrize(
    "original_error, expected_error",
    [
        (TimeoutError("timeout simulado"), ProviderTimeoutError),
        (ConnectionError("conexão simulada"), ProviderConnectionError),
        (
            httpx.ReadTimeout(
                "timeout HTTPX",
                request=httpx.Request("GET", "https://example.com"),
            ),
            ProviderTimeoutError,
        ),
        (
            httpx.ConnectError(
                "conexão HTTPX",
                request=httpx.Request("GET", "https://example.com"),
            ),
            ProviderConnectionError,
        ),
    ],
)
def test_gemini_classifica_erros_de_rede(
    provider,
    original_error,
    expected_error,
):
    provider.client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=Mock(side_effect=original_error)
        )
    )

    with pytest.raises(expected_error):
        provider.generate_response("Teste")
