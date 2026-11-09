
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

    monkeypatch.setattr(
        gemini_module.genai,
        "Client",
        lambda api_key: client,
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

    response = provider.generate_response("Olá!")

    assert response == "Olá! Sou o Gemini."

    fake_gemini_client.models.generate_content.assert_called_once()

    assert provider.last_usage == TokenUsage(
        input_tokens=10,
        output_tokens=20,
    )
