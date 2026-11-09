import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pytest

from types import SimpleNamespace
from unittest.mock import patch

import elion.core.providers.deepseek as deepseek_module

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


@pytest.mark.parametrize(
    "exception_name, expected_error",
    [
        ("AuthenticationError", ProviderAuthenticationError),
        ("APIConnectionError", ProviderConnectionError),
        ("APITimeoutError", ProviderTimeoutError),
        ("RateLimitError", ProviderRateLimitError),
    ],
)
def test_mapeia_erros_da_api(provider, exception_name, expected_error):
    fake_error = type("FakeAPIError", (Exception,), {})

    with patch.object(deepseek_module, exception_name, fake_error):
        provider.client.chat.completions.create.side_effect = fake_error(
            "Erro simulado"
        )

        with pytest.raises(expected_error):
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
