from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

import elion.core.providers.gemini as gemini_module
from elion.core.providers.base import BaseAIProvider
from elion.core.usage.models import TokenUsage


@pytest.fixture
def fake_gemini_client(monkeypatch):
    response = SimpleNamespace(
        text="Olá! Sou o Gemini.",
        usage_metadata=SimpleNamespace(
            prompt_token_count=10,
            candidates_token_count=20,
        ),
    )

    client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=Mock(return_value=response)
        )
    )

    def fake_client(*, api_key, http_options):
        client.http_options = http_options
        return client

    monkeypatch.setattr(
        gemini_module.genai,
        "Client",
        fake_client,
    )

    return client


def test_gemini_exige_api_key(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(ValueError, match="GEMINI_API_KEY"):
        gemini_module.GeminiAIProvider()


def test_gemini_herda_contrato_base(monkeypatch, fake_gemini_client):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")

    provider = gemini_module.GeminiAIProvider()

    assert isinstance(provider, BaseAIProvider)


def test_gemini_modelo_pode_ser_configurado(
    monkeypatch,
    fake_gemini_client,
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("GEMINI_MODEL", "gemini-modelo-teste")

    provider = gemini_module.GeminiAIProvider()

    assert provider.model_name == "gemini-modelo-teste"
    assert provider.model == "gemini-modelo-teste"


def test_gemini_gera_resposta_e_registra_tokens(
    monkeypatch,
    fake_gemini_client,
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")

    provider = gemini_module.GeminiAIProvider()

    result = provider.generate_conversation_result([{"role": "user", "content": "Olá!"}])

    assert result.response == "Olá! Sou o Gemini."

    fake_gemini_client.models.generate_content.assert_called_once()

    assert result.usage == TokenUsage(
        input_tokens=10,
        output_tokens=20,
    )


def test_gemini_configura_timeout_padrao(
    monkeypatch,
    fake_gemini_client,
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    monkeypatch.delenv("ELION_PROVIDER_TIMEOUT_SECONDS", raising=False)

    provider = gemini_module.GeminiAIProvider()

    assert provider.timeout_ms == 30000
    assert fake_gemini_client.http_options.timeout == 30000


def test_gemini_permite_configurar_timeout(
    monkeypatch,
    fake_gemini_client,
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("ELION_PROVIDER_TIMEOUT_SECONDS", "12.5")

    provider = gemini_module.GeminiAIProvider()

    assert provider.timeout_ms == 12500
    assert fake_gemini_client.http_options.timeout == 12500


def test_gemini_ignora_legado_timeout_ms(
    monkeypatch,
    fake_gemini_client,
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("GEMINI_TIMEOUT_MS", "90000")
    monkeypatch.delenv("ELION_PROVIDER_TIMEOUT_SECONDS", raising=False)

    provider = gemini_module.GeminiAIProvider()

    assert provider.timeout_ms == 30000
    assert fake_gemini_client.http_options.timeout == 30000


@pytest.mark.parametrize("value", ["0", "-100", "nan", "inf", "invalido"])
def test_gemini_rejeita_timeout_invalido(
    monkeypatch,
    fake_gemini_client,
    value,
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    monkeypatch.setenv("ELION_PROVIDER_TIMEOUT_SECONDS", value)

    with pytest.raises(ValueError, match="ELION_PROVIDER_TIMEOUT_SECONDS"):
        gemini_module.GeminiAIProvider()


def test_gemini_isola_uso_de_duas_tentativas_concorrentes(
    monkeypatch, fake_gemini_client
):
    monkeypatch.setenv("GEMINI_API_KEY", "chave-de-teste")
    provider = gemini_module.GeminiAIProvider()
    barrier = Barrier(2)

    def generate_content(*, model, contents):
        text = contents[-1]["parts"][0]["text"]
        number = int(text)
        barrier.wait(timeout=5)
        return SimpleNamespace(
            text=text,
            usage_metadata=SimpleNamespace(
                prompt_token_count=number,
                candidates_token_count=number + 1,
            ),
        )

    def run(number):
        return provider.generate_conversation_result([
            {"role": "user", "content": str(number)},
        ])

    fake_gemini_client.models.generate_content.side_effect = generate_content
    with ThreadPoolExecutor(max_workers=2) as executor:
        first, second = executor.map(run, (10, 30))

    assert (first.response, first.usage) == ("10", TokenUsage(10, 11))
    assert (second.response, second.usage) == ("30", TokenUsage(30, 31))
    assert not hasattr(provider, "last_usage")
