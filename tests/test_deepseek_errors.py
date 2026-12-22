from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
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


def test_deepseek_usa_timeout_configuravel_por_ambiente():
    with patch.dict(
        "os.environ",
        {
            "DEEPSEEK_API_KEY": "test-key",
            "ELION_PROVIDER_TIMEOUT_SECONDS": "12.5",
        },
        clear=True,
    ):
        with patch("elion.core.providers.deepseek.OpenAI") as openai_mock:
            provider = DeepSeekAIProvider()

    assert provider.timeout_seconds == 12.5
    assert openai_mock.call_args.kwargs["timeout"] == 12.5


@pytest.mark.parametrize("value", ["0", "-1", "nan", "inf", "invalido"])
def test_deepseek_rejeita_timeout_invalido(value):
    with patch.dict(
        "os.environ",
        {
            "DEEPSEEK_API_KEY": "test-key",
            "ELION_PROVIDER_TIMEOUT_SECONDS": value,
        },
        clear=True,
    ):
        with patch("elion.core.providers.deepseek.OpenAI"):
            with pytest.raises(ValueError, match="ELION_PROVIDER_TIMEOUT_SECONDS"):
                DeepSeekAIProvider()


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
    create = provider.client.chat.completions.create
    messages = [{"role": "user", "content": "Olá!"}]
    create.return_value = SimpleNamespace(
        choices=[SimpleNamespace(message=SimpleNamespace(content="Resposta anterior"))],
        usage=SimpleNamespace(prompt_tokens=10, completion_tokens=20),
    )
    previous = provider.generate_conversation_result(messages)
    assert previous.usage == TokenUsage(10, 20)

    response = SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=SimpleNamespace(content="Resposta válida")
            )
        ],
        usage=None,
    )

    provider.client.chat.completions.create.return_value = response

    result = provider.generate_conversation_result([{"role": "user", "content": "Olá!"}])

    assert result.usage is None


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

    result = provider.generate_conversation_result([{"role": "user", "content": "Olá!"}])

    assert result.usage is None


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


def test_deepseek_isola_uso_de_duas_tentativas_concorrentes(provider):
    barrier = Barrier(2)

    def create(*, messages, **kwargs):
        text = messages[-1]["content"]
        number = int(text)
        barrier.wait(timeout=5)
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
            usage=SimpleNamespace(prompt_tokens=number, completion_tokens=number + 1),
        )

    def run(number):
        return provider.generate_conversation_result([
            {"role": "user", "content": str(number)},
        ])

    provider.client.chat.completions.create.side_effect = create
    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.map(run, (10, 30))

    assert (first.response, first.usage) == ("10", TokenUsage(10, 11))
    assert (second.response, second.usage) == ("30", TokenUsage(30, 31))
    assert not hasattr(provider, "last_usage")
