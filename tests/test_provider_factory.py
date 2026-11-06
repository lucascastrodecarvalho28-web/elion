import pytest

from elion.core.providers.base import BaseAIProvider
from elion.core.providers.factory import (
    create_provider,
    list_providers,
    register_provider,
)


class TestProvider(BaseAIProvider):
    provider_name = "test_provider"
    model_name = "test_model"

    def generate_response(self, message: str) -> str:
        return f"Teste: {message}"


class AnotherTestProvider(BaseAIProvider):
    provider_name = "another_test_provider"
    model_name = "another_test_model"

    def generate_response(self, message: str) -> str:
        return f"Outro teste: {message}"


def test_registra_provider_dinamicamente():
    register_provider("provider_test_dynamic", TestProvider)
    provider = create_provider("provider_test_dynamic")
    assert isinstance(provider, TestProvider)


def test_lista_providers_registrados():
    register_provider("provider_test_listing", TestProvider)

    providers = list_providers()

    assert "mock" in providers
    assert "deepseek" in providers
    assert "provider_test_listing" in providers


def test_rejeita_provider_duplicado():
    register_provider("provider_test_duplicate", TestProvider)

    with pytest.raises(ValueError, match="já registrado"):
        register_provider("provider_test_duplicate", TestProvider)


def test_rejeita_classe_que_nao_e_provider():
    with pytest.raises(TypeError, match="herdar de BaseAIProvider"):
        register_provider("provider_test_invalid", str)


def test_rejeita_nome_vazio():
    with pytest.raises(ValueError, match="não pode ser vazio"):
        register_provider("", TestProvider)


def test_permite_substituicao_explicita():
    register_provider("provider_test_replace", TestProvider)
    register_provider(
        "provider_test_replace",
        AnotherTestProvider,
        replace=True,
    )

    provider = create_provider("provider_test_replace")
    assert isinstance(provider, AnotherTestProvider)
