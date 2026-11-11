import pytest

from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.usage.pricing_registry import PricingRegistry


class CapableProvider(MockAIProvider):
    def __init__(self, name, capabilities):
        self.provider_name = name
        self.model_name = "test-model"
        self._capabilities = capabilities

    @property
    def capabilities(self):
        return self._capabilities


def create_catalog():
    return ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=PricingRegistry(),
    )


def test_router_seleciona_provider_com_capacidade_exigida():
    provider = CapableProvider(
        "vision-provider",
        ProviderCapabilities(vision=True),
    )

    router = ModelRouter(
        providers=[provider],
        catalog=create_catalog(),
    )

    selected = router.select(required_capabilities=["vision"])

    assert selected is provider


def test_router_rejeita_capacidade_confirmadamente_indisponivel():
    provider = CapableProvider(
        "text-provider",
        ProviderCapabilities(vision=False),
    )

    router = ModelRouter(
        providers=[provider],
        catalog=create_catalog(),
    )

    with pytest.raises(LookupError):
        router.select(required_capabilities=["vision"])


def test_router_nao_considera_capacidade_desconhecida_confirmada():
    provider = CapableProvider(
        "unknown-provider",
        ProviderCapabilities(vision=None),
    )

    router = ModelRouter(
        providers=[provider],
        catalog=create_catalog(),
    )

    with pytest.raises(LookupError):
        router.select(required_capabilities=["vision"])


def test_router_exige_todas_as_capacidades_solicitadas():
    provider = CapableProvider(
        "partial-provider",
        ProviderCapabilities(vision=True, tools=False),
    )

    router = ModelRouter(
        providers=[provider],
        catalog=create_catalog(),
    )

    with pytest.raises(LookupError):
        router.select(required_capabilities=["vision", "tools"])


def test_router_rejeita_capacidade_inexistente():
    provider = CapableProvider(
        "test-provider",
        ProviderCapabilities(),
    )

    router = ModelRouter(
        providers=[provider],
        catalog=create_catalog(),
    )

    with pytest.raises(ValueError):
        router.select(required_capabilities=["telepathy"])


def test_router_rejeita_lista_de_providers_invalida():
    with pytest.raises(TypeError):
        ModelRouter(
            providers="inválido",
            catalog=create_catalog(),
        )


from elion.core.routing.model_router import ModelRouter


def test_router_rejeita_provider_id_duplicado():
    first = CapableProvider(
        "gemini",
        ProviderCapabilities(vision=True),
    )
    second = CapableProvider(
        "gemini",
        ProviderCapabilities(vision=True),
    )

    with pytest.raises(ValueError, match="provider_id duplicado"):
        ModelRouter(
            providers=[first, second],
            catalog=create_catalog(),
        )
