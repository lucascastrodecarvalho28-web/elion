import pytest

from elion.core.providers.capabilities import ProviderCapabilities


def test_capacidades_padrao_sao_desconhecidas():
    capabilities = ProviderCapabilities()

    assert capabilities.streaming is None
    assert capabilities.tools is None
    assert capabilities.vision is None
    assert capabilities.audio_input is None
    assert capabilities.audio_output is None
    assert capabilities.structured_output is None


def test_capacidades_aceitam_valores_explicitos():
    capabilities = ProviderCapabilities(
        streaming=True,
        tools=False,
        vision=True,
    )

    assert capabilities.streaming is True
    assert capabilities.tools is False
    assert capabilities.vision is True


def test_capacidades_sao_imutaveis():
    capabilities = ProviderCapabilities(streaming=True)

    with pytest.raises(AttributeError):
        capabilities.streaming = False


def test_capacidades_sao_independentes():
    first = ProviderCapabilities(streaming=True)
    second = ProviderCapabilities(vision=True)

    assert first.streaming is True
    assert first.vision is None
    assert second.streaming is None
    assert second.vision is True

def test_mock_declara_identidade_e_capacidades():
    from elion.core.providers.mock import MockAIProvider

    provider = MockAIProvider()

    assert provider.provider_id == "mock:mock-model"
    assert provider.capabilities.streaming is False
    assert provider.capabilities.tools is False
    assert provider.capabilities.vision is False
    assert provider.capabilities.audio_input is False
    assert provider.capabilities.audio_output is False
    assert provider.capabilities.structured_output is False

def test_deepseek_declara_identidade_e_capacidades_desconhecidas():
    from unittest.mock import patch

    from elion.core.providers.deepseek import DeepSeekAIProvider

    with patch.dict("os.environ", {"DEEPSEEK_API_KEY": "chave-de-teste"}):
        provider = DeepSeekAIProvider.__new__(DeepSeekAIProvider)

    assert provider.provider_name == "deepseek"
    assert provider.model_name == "deepseek-v4-pro"
    assert provider.provider_id == "deepseek:deepseek-v4-pro"

    assert provider.capabilities.streaming is None
    assert provider.capabilities.tools is None
    assert provider.capabilities.vision is None
    assert provider.capabilities.audio_input is None
    assert provider.capabilities.audio_output is None
    assert provider.capabilities.structured_output is None
