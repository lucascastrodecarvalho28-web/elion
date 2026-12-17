import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest
import httpx

from types import SimpleNamespace
from unittest.mock import patch

from openai import (
    APIError,
    APIStatusError,
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    RateLimitError,
)

from elion.core.providers.deepseek import DeepSeekAIProvider
from elion.core.errors import (
    ProviderAuthenticationError,
    ProviderConnectionError,
    ProviderTimeoutError,
    ProviderRateLimitError,
    ProviderResponseError,
)
from elion.core.usage.models import TokenUsage


@pytest.fixture
def provider():
    with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "test-key"}):
        with patch("elion.core.providers.deepseek.OpenAI"):
            yield DeepSeekAIProvider()


def test_mapeia_authentication_error_real(provider):
    request = httpx.Request("POST", "https://api.deepseek.com")
    error = AuthenticationError(
        "Erro simulado",
        response=httpx.Response(401, request=request),
        body=None,
    )
    provider.client.chat.completions.create.side_effect = error

    with pytest.raises(ProviderAuthenticationError):
        provider.generate_response("Olá, ELION!")


def test_mapeia_rate_limit_error_real(provider):
    request = httpx.Request("POST", "https://api.deepseek.com")
    error = RateLimitError(
        "Erro simulado",
        response=httpx.Response(429, request=request),
        body=None,
    )
    provider.client.chat.completions.create.side_effect = error

    with pytest.raises(ProviderRateLimitError):
        provider.generate_response("Olá, ELION!")


def test_mapeia_api_timeout_error_real(provider):
    request = httpx.Request("POST", "https://api.deepseek.com")
    error = APITimeoutError(request=request)
    provider.client.chat.completions.create.side_effect = error

    with pytest.raises(ProviderTimeoutError):
        provider.generate_response("Olá, ELION!")


def test_mapeia_api_connection_error_real(provider):
    request = httpx.Request("POST", "https://api.deepseek.com")
    error = APIConnectionError(request=request)
    provider.client.chat.completions.create.side_effect = error

    with pytest.raises(ProviderConnectionError):
        provider.generate_response("Olá, ELION!")


@pytest.mark.parametrize(
    "status, expected_error",
    [
        (400, ProviderResponseError),
        (401, ProviderAuthenticationError),
        (403, ProviderAuthenticationError),
        (404, ProviderResponseError),
        (408, ProviderTimeoutError),
        (429, ProviderRateLimitError),
        (500, ProviderConnectionError),
        (503, ProviderConnectionError),
        (504, ProviderTimeoutError),
    ],
)
def test_mapeia_erros_http_genericos(provider, status, expected_error):
    request = httpx.Request("POST", "https://api.deepseek.com")
    error = APIStatusError(
        "Erro simulado",
        response=httpx.Response(status, request=request),
        body=None,
    )
    provider.client.chat.completions.create.side_effect = error

    with pytest.raises(expected_error):
        provider.generate_response("Olá, ELION!")


def test_mapeia_api_error_generico(provider):
    request = httpx.Request("POST", "https://api.deepseek.com")
    error = APIError("Erro simulado", request=request, body=None)
    provider.client.chat.completions.create.side_effect = error

    with pytest.raises(ProviderResponseError):
        provider.generate_response("Olá, ELION!")


def test_rejeita_resposta_sem_choices(provider):
    provider.client.chat.completions.create.return_value = (
        SimpleNamespace(choices=[])
    )

    with pytest.raises(ProviderResponseError):
        provider.generate_response("Olá!")


def test_rejeita_conteudo_vazio(provider):
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="   ")
            )
        ],
        usage=None,
    )

    provider.client.chat.completions.create.return_value = response

    with pytest.raises(ProviderResponseError):
        provider.generate_response("Olá!")


def test_usage_ausente_nao_reaproveita_tokens(provider):
    provider.last_usage = TokenUsage(
        input_tokens=10,
        output_tokens=20,
    )

    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="Resposta válida")
            )
        ],
        usage=None,
    )

    provider.client.chat.completions.create.return_value = response

    provider.generate_response("Olá!")

    assert provider.last_usage is None


def test_usage_invalido_nao_registra_tokens(provider):
    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="Resposta válida")
            )
        ],
        usage=SimpleNamespace(
            prompt_tokens=-1,
            completion_tokens=10,
        ),
    )

    provider.client.chat.completions.create.return_value = response

    provider.generate_response("Olá!")

    assert provider.last_usage is None


def test_modelo_padrao_continua_pro(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "chave-de-teste")
    monkeypatch.delenv("DEEPSEEK_MODEL", raising=False)

    provider = DeepSeekAIProvider()

    assert provider.model == "deepseek-v4-pro"
    assert provider.model_name == "deepseek-v4-pro"


def test_modelo_flash_pode_ser_configurado(monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "chave-de-teste")
    monkeypatch.setenv("DEEPSEEK_MODEL", "deepseek-flash")

    provider = DeepSeekAIProvider()

    assert provider.model == "deepseek-flash"
    assert provider.model_name == "deepseek-flash"
