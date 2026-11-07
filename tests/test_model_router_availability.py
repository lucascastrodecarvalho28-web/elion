import pytest

from elion.core.providers.availability import (
    AvailabilityRegistry,
    AvailabilityStatus,
)
from elion.core.providers.capabilities import ProviderCapabilities
from elion.core.providers.catalog import ProviderCatalog
from elion.core.providers.metadata_registry import MetadataRegistry
from elion.core.providers.mock import MockAIProvider
from elion.core.routing.model_router import ModelRouter
from elion.core.usage.pricing_registry import PricingRegistry


class AvailabilityTestProvider(MockAIProvider):
    def __init__(self, name):
        self.provider_name = name
        self.model_name = "test-model"

    @property
    def capabilities(self):
        return ProviderCapabilities(vision=True)


def create_router(providers, availability):
    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=PricingRegistry(),
    )

    return ModelRouter(
        providers=providers,
        catalog=catalog,
        availability_registry=availability,
    )


def test_router_seleciona_provider_disponivel():
    provider = AvailabilityTestProvider("available")

    registry = AvailabilityRegistry()
    registry.set_status(
        provider.provider_id,
        AvailabilityStatus.AVAILABLE,
    )

    router = create_router([provider], registry)

    assert router.select(["vision"]) is provider


def test_router_rejeita_provider_indisponivel():
    provider = AvailabilityTestProvider("unavailable")

    registry = AvailabilityRegistry()
    registry.set_status(
        provider.provider_id,
        AvailabilityStatus.UNAVAILABLE,
    )

    router = create_router([provider], registry)

    with pytest.raises(LookupError):
        router.select(["vision"])


def test_router_rejeita_disponibilidade_desconhecida():
    provider = AvailabilityTestProvider("unknown")

    router = create_router([provider], AvailabilityRegistry())

    with pytest.raises(LookupError):
        router.select(["vision"])


def test_router_prefere_provider_disponivel():
    unavailable = AvailabilityTestProvider("unavailable")
    available = AvailabilityTestProvider("available")

    registry = AvailabilityRegistry()
    registry.set_status(
        unavailable.provider_id,
        AvailabilityStatus.UNAVAILABLE,
    )
    registry.set_status(
        available.provider_id,
        AvailabilityStatus.AVAILABLE,
    )

    router = create_router([unavailable, available], registry)

    assert router.select(["vision"]) is available


def test_router_sem_registro_preserva_comportamento_anterior():
    provider = AvailabilityTestProvider("legacy")

    catalog = ProviderCatalog(
        metadata_registry=MetadataRegistry(),
        pricing_registry=PricingRegistry(),
    )

    router = ModelRouter([provider], catalog)

    assert router.select(["vision"]) is provider
