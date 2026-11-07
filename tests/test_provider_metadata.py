import pytest

from elion.core.providers.metadata import ProviderMetadata
from elion.core.providers.metadata_registry import MetadataRegistry


def test_cria_metadados_com_informacoes_completas():
    metadata = ProviderMetadata(
        display_name="DeepSeek V4 Pro",
        manufacturer="DeepSeek",
        description="Modelo de inteligência artificial.",
        context_window_tokens=128000,
        max_output_tokens=8192,
    )

    assert metadata.display_name == "DeepSeek V4 Pro"
    assert metadata.manufacturer == "DeepSeek"
    assert metadata.context_window_tokens == 128000
    assert metadata.max_output_tokens == 8192


def test_permite_metadados_opcionais_desconhecidos():
    metadata = ProviderMetadata(display_name="Modelo desconhecido")

    assert metadata.manufacturer is None
    assert metadata.description is None
    assert metadata.context_window_tokens is None
    assert metadata.max_output_tokens is None


def test_rejeita_nome_de_exibicao_vazio():
    with pytest.raises(ValueError):
        ProviderMetadata(display_name="   ")


@pytest.mark.parametrize(
    "field",
    ["context_window_tokens", "max_output_tokens"],
)
@pytest.mark.parametrize("value", [-1, 0, 1.5, True])
def test_rejeita_limites_de_tokens_invalidos(field, value):
    with pytest.raises(ValueError):
        ProviderMetadata(display_name="Modelo", **{field: value})


def test_registra_e_consulta_metadados():
    registry = MetadataRegistry()
    metadata = ProviderMetadata(display_name="DeepSeek V4 Pro")

    registry.register("deepseek:deepseek-v4-pro", metadata)

    assert registry.get("deepseek:deepseek-v4-pro") == metadata


def test_retorna_none_quando_metadados_nao_existem():
    registry = MetadataRegistry()

    assert registry.get("provider:inexistente") is None


def test_permite_atualizar_metadados_existentes():
    registry = MetadataRegistry()

    primeiro = ProviderMetadata(display_name="Modelo antigo")
    segundo = ProviderMetadata(display_name="Modelo atualizado")

    registry.register("provider:model", primeiro)
    registry.register("provider:model", segundo)

    assert registry.get("provider:model") == segundo


def test_rejeita_identificador_vazio():
    registry = MetadataRegistry()
    metadata = ProviderMetadata(display_name="Modelo")

    with pytest.raises(ValueError):
        registry.register("   ", metadata)


def test_rejeita_objeto_que_nao_e_metadata():
    registry = MetadataRegistry()

    with pytest.raises(TypeError):
        registry.register("provider:model", "metadados inválidos")
