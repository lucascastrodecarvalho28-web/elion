import pytest

from elion.core.providers.base import BaseAIProvider


class ConcreteTestProvider(BaseAIProvider):
    provider_name = "test"
    model_name = "test-model"

    def generate_response(self, message: str) -> str:
        return f"Resposta: {message}"


def test_base_provider_nao_pode_ser_instanciado():
    with pytest.raises(TypeError):
        BaseAIProvider()


def test_provider_id_combina_provider_e_modelo():
    provider = ConcreteTestProvider()

    assert provider.provider_id == "test:test-model"

def test_provider_retorna_capacidades_desconhecidas():
    provider = ConcreteTestProvider()

    assert provider.capabilities.streaming is None
    assert provider.capabilities.tools is None
    assert provider.capabilities.vision is None
    assert provider.capabilities.audio_input is None
    assert provider.capabilities.audio_output is None
    assert provider.capabilities.structured_output is None
